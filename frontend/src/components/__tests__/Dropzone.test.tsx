import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { Dropzone } from '../Dropzone';

describe('Dropzone', () => {
  it('accepts a selected file via input', () => {
    const onFile = vi.fn();
    render(<Dropzone onFileSelected={onFile} />);

    const input = screen.getByLabelText(/select media file to inspect/i);
    const file = new File([new Uint8Array([137, 80, 78, 71])], 'sample.png', {
      type: 'image/png',
    });

    fireEvent.change(input, { target: { files: [file] } });
    expect(onFile).toHaveBeenCalledTimes(1);
    expect(onFile).toHaveBeenCalledWith(file);
  });
});
