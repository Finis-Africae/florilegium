// What the person did, on its way to the server. Everything shows at once on screen; this list is
// saved on the device and sent in small batches, so nothing is lost without a connection.
export type Action = { kind: string; paper: number; on?: boolean };
type Disk = { get(): Promise<string | null>; set(value: string): Promise<unknown> };

export class Outbox {
  private waiting: Action[] = [];
  private sending: Promise<void> | null = null;
  private timer: ReturnType<typeof setTimeout> | null = null;
  private retrying = false;
  private opened: Promise<void>;
  private disk: Disk;
  private post: (actions: Action[], leaving: boolean) => Promise<unknown>;
  private delay: number;

  constructor(disk: Disk, post: (actions: Action[], leaving: boolean) => Promise<unknown>, delay = 2500) {
    this.disk = disk; this.post = post; this.delay = delay;
    this.opened = disk.get().then((s) => { this.waiting = [...JSON.parse(s ?? '[]'), ...this.waiting]; }).catch(() => {}); // damaged: start afresh
  }

  add(...actions: Action[]) {
    this.waiting.push(...actions);
    void this.opened.then(() => this.save());
    if (this.retrying) this.stop(); // something new: no need to wait out the pause after a failure
    this.later(this.delay);
  }
  private stop() { if (this.timer) clearTimeout(this.timer); this.timer = null; this.retrying = false; }
  private later(ms: number) {
    this.timer ??= setTimeout(() => { this.stop(); void this.flush().catch(() => {}); }, ms);
    (this.timer as { unref?: () => void }).unref?.(); // only in tests: do not keep Node running
  }

  /** Send everything. Rejects if the server cannot be reached; what was not sent stays in the list. */
  flush(leaving = false): Promise<void> {
    this.stop();
    this.sending ??= this.run(leaving).catch((e) => { this.later(this.delay * 8); this.retrying = true; throw e; }).finally(() => { this.sending = null; });
    return this.sending;
  }
  private async run(leaving: boolean) {
    await this.opened;
    while (this.waiting.length) {
      const batch = this.waiting.slice(0, 200);
      try { await this.post(batch, leaving); } catch (e) {
        if ((e as { temporary?: boolean }).temporary !== false) throw e; // refused for good: do not block the rest
      }
      this.waiting.splice(0, batch.length);
      await this.save();
    }
  }
  private save() { return this.disk.set(JSON.stringify(this.waiting)); }
  get size() { return this.waiting.length; }
}
