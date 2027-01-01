import { useRef, useState } from 'react';
import { FolderOpen, Upload } from 'lucide-react';

interface DropzoneProps {
  title: string;
  subtitle: string;
  accept: string;
  multiple?: boolean;
  allowFolder?: boolean;
  uploadingPct?: number | null;
  onFiles: (files: File[]) => void;
}

export function Dropzone({
  title,
  subtitle,
  accept,
  multiple = false,
  allowFolder = false,
  uploadingPct = null,
  onFiles,
}: DropzoneProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const folderRef = useRef<HTMLInputElement>(null);
  const [dragover, setDragover] = useState(false);

  return (
    <div>
      <div
        className={`dropzone ${dragover ? 'dragover' : ''}`}
        tabIndex={0}
        role="button"
        aria-label={title}
        onClick={() => inputRef.current?.click()}
        onKeyDown={(e) => {
          if (e.key === 'Enter' || e.key === ' ') {
            e.preventDefault();
            inputRef.current?.click();
          }
        }}
        onDragOver={(e) => {
          e.preventDefault();
          setDragover(true);
        }}
        onDragLeave={() => setDragover(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragover(false);
          const list = Array.from(e.dataTransfer?.files || []);
          if (list.length > 0) onFiles(multiple ? list : [list[0]]);
        }}
      >
        <input
          ref={inputRef}
          type="file"
          accept={accept}
          multiple={multiple}
          hidden
          onChange={(e) => {
            const list = Array.from(e.target.files || []);
            if (list.length > 0) onFiles(multiple ? list : [list[0]]);
            e.target.value = '';
          }}
        />
        {allowFolder && (
          <input
            ref={folderRef}
            type="file"
            multiple
            hidden
            {...({ webkitdirectory: '', directory: '' } as Record<string, string>)}
            onChange={(e) => {
              const list = Array.from(e.target.files || []);
              if (list.length > 0) onFiles(list);
              e.target.value = '';
            }}
          />
        )}
        <div className="dropzone-icon">
          <Upload size={20} />
        </div>
        <div className="dropzone-title">{title}</div>
        <div className="dropzone-sub">{subtitle}</div>
        {allowFolder && (
          <button
            type="button"
            className="btn btn-sm"
            onClick={(e) => {
              e.stopPropagation();
              folderRef.current?.click();
            }}
          >
            <FolderOpen size={14} />
            Select Folder
          </button>
        )}
      </div>
      {uploadingPct !== null && (
        <div style={{ marginTop: 10 }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12, marginBottom: 4 }}>
            <span>Uploading &amp; probing media...</span>
            <span className="mono">{uploadingPct}%</span>
          </div>
          <div className="progress-track">
            <div className="progress-fill" style={{ width: `${uploadingPct}%` }} />
          </div>
        </div>
      )}
    </div>
  );
}
