import datetime
import json
import shutil
import struct
import subprocess
import zlib
from pathlib import Path

import c2pa
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID
from PIL import Image, PngImagePlugin


def create_test_c2pa_signed_png(
    dest: Path,
    digital_source_type: str = "http://cv.iptc.org/newscodes/digitalsourcetype/trainedAlgorithmicMedia",
    action: str = "c2pa.created",
) -> Path:
    now = datetime.datetime.now(datetime.UTC)
    ca_key = ec.generate_private_key(ec.SECP256R1())
    ca_name = x509.Name(
        [
            x509.NameAttribute(NameOID.COMMON_NAME, "ProvLog Test Root CA"),
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, "ProvLog"),
        ]
    )
    ca_cert = (
        x509.CertificateBuilder()
        .subject_name(ca_name)
        .issuer_name(ca_name)
        .public_key(ca_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=365))
        .add_extension(x509.BasicConstraints(ca=True, path_length=1), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=False,
                content_commitment=False,
                key_encipherment=False,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=True,
                crl_sign=True,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
        .add_extension(
            x509.SubjectKeyIdentifier.from_public_key(ca_key.public_key()),
            critical=False,
        )
        .sign(ca_key, hashes.SHA256())
    )

    leaf_key = ec.generate_private_key(ec.SECP256R1())
    leaf_name = x509.Name(
        [
            x509.NameAttribute(NameOID.COMMON_NAME, "ProvLog Test Signer"),
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, "ProvLog"),
        ]
    )
    leaf_cert = (
        x509.CertificateBuilder()
        .subject_name(leaf_name)
        .issuer_name(ca_name)
        .public_key(leaf_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(minutes=5))
        .not_valid_after(now + datetime.timedelta(days=30))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True,
                content_commitment=False,
                key_encipherment=False,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=False,
                crl_sign=False,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
        .add_extension(
            x509.ExtendedKeyUsage([x509.ExtendedKeyUsageOID.EMAIL_PROTECTION]),
            critical=False,
        )
        .add_extension(
            x509.SubjectKeyIdentifier.from_public_key(leaf_key.public_key()),
            critical=False,
        )
        .add_extension(
            x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()),
            critical=False,
        )
        .sign(ca_key, hashes.SHA256())
    )

    cert_chain = leaf_cert.public_bytes(serialization.Encoding.PEM) + ca_cert.public_bytes(
        serialization.Encoding.PEM
    )
    key_pem = leaf_key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )

    src = dest.with_suffix(".raw.png")
    Image.new("RGB", (64, 64), (42, 110, 180)).save(src, "PNG")

    actions_list = (
        [
            {
                "action": "c2pa.created",
                "digitalSourceType": "http://cv.iptc.org/newscodes/digitalsourcetype/digitalCapture",
            },
            {"action": action, "digitalSourceType": digital_source_type},
        ]
        if action != "c2pa.created"
        else [
            {"action": action, "digitalSourceType": digital_source_type},
        ]
    )
    manifest = {
        "claim_generator": "ProvLogTest/1.0",
        "assertions": [
            {
                "label": "c2pa.actions",
                "data": {"actions": actions_list},
            }
        ],
    }
    signer_info = c2pa.C2paSignerInfo(
        alg=b"es256",
        sign_cert=cert_chain,
        private_key=key_pem,
        ta_url=None,
    )
    with (
        c2pa.Signer.from_info(signer_info) as signer,
        c2pa.Builder(json.dumps(manifest)) as builder,
    ):
        builder.sign_file(str(src), str(dest), signer)

    src.unlink(missing_ok=True)
    return dest


def tamper_png_idat(src: Path, dest: Path) -> Path:
    """Tamper with the embedded C2PA caBX chunk while keeping PNG chunk CRCs valid."""
    raw = bytearray(src.read_bytes())
    offset = 8  # PNG signature
    while offset + 12 <= len(raw):
        chunk_len = struct.unpack(">I", raw[offset : offset + 4])[0]
        chunk_type = raw[offset + 4 : offset + 8]
        data_start = offset + 8
        data_end = data_start + chunk_len
        if chunk_type == b"caBX" and chunk_len > 32:
            # Flip a byte near the end of the JUMBF signature payload and update PNG CRC
            raw[data_end - 8] ^= 0xFF
            new_crc = zlib.crc32(bytes(raw[offset + 4 : data_end])) & 0xFFFFFFFF
            raw[data_end : data_end + 4] = struct.pack(">I", new_crc)
            break
        offset = data_end + 4
    dest.write_bytes(bytes(raw))
    return dest


def create_png_with_a1111_params(dest: Path) -> Path:
    info = PngImagePlugin.PngInfo()
    info.add_text(
        "parameters",
        (
            "a sunlit studio desk\n"
            "Steps: 28, Sampler: DPM++ 2M, CFG scale: 7, Seed: 42, Model: flux1-dev"
        ),
    )
    Image.new("RGB", (64, 64), (20, 40, 60)).save(dest, "PNG", pnginfo=info)
    return dest


def create_jpeg_with_exiftool_tags(dest: Path, tags: dict[str, str]) -> Path:
    Image.new("RGB", (96, 96), (90, 120, 140)).save(dest, "JPEG", quality=92)
    exiftool = shutil.which("exiftool")
    assert exiftool is not None
    args = [exiftool, "-overwrite_original"]
    for key, value in tags.items():
        args.append(f"-{key}={value}")
    args.append(str(dest))
    proc = subprocess.run(args, capture_output=True, text=True, check=False)
    assert proc.returncode == 0, proc.stderr
    return dest


def create_test_mp4(dest: Path, comment: str | None = None) -> Path:
    ffmpeg = shutil.which("ffmpeg")
    assert ffmpeg is not None
    cmd = [
        ffmpeg,
        "-y",
        "-f",
        "lavfi",
        "-i",
        "color=c=navy:s=160x120:d=1",
        "-pix_fmt",
        "yuv420p",
    ]
    if comment:
        cmd.extend(["-metadata", f"comment={comment}"])
    cmd.append(str(dest))
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    assert proc.returncode == 0, proc.stderr
    return dest
