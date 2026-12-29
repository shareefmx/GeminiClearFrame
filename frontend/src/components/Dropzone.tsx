import { UploadCloud } from 'lucide-react';
import { useRef, useState, type ChangeEvent, type DragEvent } from 'react';
import { Button } from './Button';

interface DropzoneProps {
  onFileSelected: (file: File) => void;
  disabled?: boolean;
  maxImageMb?: number;
  maxVideoMb?: number;
}

export function Dropzone({
  onFileSelected,
  disabled = false,
  maxImageMb = 25,
  maxVideoMb = 500,
}: DropzoneProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);

  const handleFiles = (files: FileList | null) => {
    const file = files?.[0];
    if (file && !disabled) {
      onFileSelected(file);
    }
  };

  const onDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setDragging(false);
    handleFiles(e.dataTransfer.files);
  };

  const onChange = (e: ChangeEvent<HTMLInputElement>) => {
    handleFiles(e.target.files);
    e.target.value = '';
  };

  return (
    <div
      onDragOver={(e) => {
        e.preventDefault();
        if (!disabled) setDragging(true);
      }}
      onDragLeave={() => setDragging(false)}
      onDrop={onDrop}
      style={{
        border: `1.5px dashed ${dragging ? 'var(--accent)' : 'var(--border)'}`,
        borderRadius: 12,
        padding: 22,
        textAlign: 'center',
        background: dragging ? 'var(--accent-soft)' : 'var(--surface-soft)',
        display: 'grid',
        gap: 10,
        justifyItems: 'center',
      }}
    >
      <input
        ref={inputRef}
        type="file"
        accept=".jpg,.jpeg,.png,.webp,.mp4,.mov,image/jpeg,image/png,image/webp,video/mp4,video/quicktime"
        onChange={onChange}
        disabled={disabled}
        aria-label="Select media file to inspect"
        style={{ display: 'none' }}
      />
      <UploadCloud size={28} color="var(--accent)" aria-hidden="true" />
      <div>
        <div style={{ fontWeight: 600 }}>Drop media file here</div>
        <div style={{ fontSize: 12.5, color: 'var(--muted)' }}>
          JPG, PNG, WebP (up to {maxImageMb} MB) · MP4, MOV (up to {maxVideoMb} MB)
        </div>
      </div>
      <Button
        variant="primary"
        disabled={disabled}
        onClick={() => inputRef.current?.click()}
      >
        Choose file
      </Button>
    </div>
  );
}
