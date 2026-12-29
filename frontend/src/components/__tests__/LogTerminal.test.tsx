import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { subscribeJobEvents } from '../../lib/sse';
import { LogTerminal } from '../LogTerminal';

class MockEventSource {
  static instances: MockEventSource[] = [];
  public url: string;
  public onopen: (() => void) | null = null;
  public onerror: (() => void) | null = null;
  private listeners: Record<string, ((ev: MessageEvent) => void)[]> = {};

  constructor(url: string) {
    this.url = url;
    MockEventSource.instances.push(this);
  }

  addEventListener(type: string, cb: (ev: MessageEvent) => void) {
    this.listeners[type] = this.listeners[type] ?? [];
    this.listeners[type].push(cb);
  }

  emit(type: string, data: unknown) {
    const ev = { data: JSON.stringify(data) } as MessageEvent;
    for (const cb of this.listeners[type] ?? []) {
      cb(ev);
    }
  }

  close() {}
}

describe('LogTerminal & SSE reconnect', () => {
  afterEach(() => {
    MockEventSource.instances = [];
    vi.restoreAllMocks();
    vi.useRealTimers();
  });

  it('reconnects SSE from the last received seq', () => {
    vi.useFakeTimers();
    vi.stubGlobal('EventSource', MockEventSource);

    const events: number[] = [];
    const stop = subscribeJobEvents('job-123', {
      onEvent: (ev) => events.push(ev.seq),
    });

    expect(MockEventSource.instances).toHaveLength(1);
    expect(MockEventSource.instances[0]!.url).toContain('since_seq=0');

    MockEventSource.instances[0]!.emit('job_event', {
      seq: 2,
      time: '2026-12-29T08:00:00Z',
      level: 'info',
      step: 'c2pa_read',
      message: 'Reading C2PA',
      progress: 40,
    });
    expect(events).toEqual([2]);

    // Simulate connection drop and verify reconnect uses since_seq=2
    MockEventSource.instances[0]!.onerror?.();
    vi.advanceTimersByTime(1000);

    expect(MockEventSource.instances).toHaveLength(2);
    expect(MockEventSource.instances[1]!.url).toContain('since_seq=2');
    stop();
  });

  it('renders progress, log levels, and supports copy', async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.assign(navigator, { clipboard: { writeText } });

    render(
      <LogTerminal
        connectionState="live"
        jobFilename="photo.png"
        events={[
          {
            seq: 1,
            time: '2026-12-29T08:00:00Z',
            level: 'info',
            step: 'upload',
            message: 'Validated image/png',
            progress: 20,
          },
          {
            seq: 2,
            time: '2026-12-29T08:00:01Z',
            level: 'success',
            step: 'completed',
            message: 'Inspection completed',
            progress: 100,
          },
        ]}
      />,
    );

    expect(screen.getByRole('progressbar')).toHaveAttribute('aria-valuenow', '100');
    expect(screen.getByText(/Validated image\/png/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: /copy processing logs/i }));
    expect(writeText).toHaveBeenCalledTimes(1);
    expect(writeText.mock.calls[0]![0]).toContain('#2');
  });
});
