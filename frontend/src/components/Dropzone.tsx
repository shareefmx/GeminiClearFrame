import { UploadCloud } from 'lucide-react';
import { useRef, useState, type ChangeEvent, type DragEvent } from 'react';
import { Button } from './Button';

interface DropzoneProps {
  onFileSelected: (file: File) => void;
  onMultipleSelected?: (files: File[]) => void;
  multiple?: boolean;
  accept?: string;
  subtitle?: string;
  disabled?: boolean;
}

export function Dropzone({
  onFileSelected,
  onMultipleSelected,
  multiple = false,
  accept = '.jpg,.jpeg,.png,.webp,.tiff,.tif,.bmp,.heic,.mp4,.mov,.mkv,.webm,.avi',
  subtitle = 'JPG, PNG, WebP, TIFF, BMP (≤ 25 MB) · MP4, MOV, MKV, WEBM, AVI (≤ 500 MB)',
  disabled = false,
}: DropzoneProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);

  const handleFiles = (files: FileList | null) => {
    if (!files || files.length === 0 || disabled) return;
    if (multiple && onMultipleSelected) {
      onMultipleSelected(Array.from(files));
    } else if (files[0]) {
      onFileSelected(files[0]);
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
        accept={accept}
        multiple={multiple}
        onChange={onChange}
        disabled={disabled}
        aria-label="Select media file to inspect"
        style={{ display: 'none' }}
      />
      <UploadCloud size={28} color="var(--accent)" aria-hidden="true" />
      <div>
        <div style={{ fontWeight: 600 }}>
          {multiple ? 'Drop media files here' : 'Drop media file here'}
        </div>
        <div style={{ fontSize: 12.5, color: 'var(--muted)' }}>{subtitle}</div>
      </div>
      <Button
        variant="primary"
        disabled={disabled}
        onClick={() => inputRef.current?.click()}
      >
        {multiple ? 'Choose files' : 'Choose file'}
      </Button>
    </div>
  );
}
