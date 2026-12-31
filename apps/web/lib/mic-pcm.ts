/**
 * Capture the microphone and emit 16 kHz mono PCM16 (little-endian) chunks,
 * the format the gateway's streaming STT endpoint expects.
 * Uses an AudioWorklet so capture never blocks the main thread.
 */
const WORKLET = `
class PcmCapture extends AudioWorkletProcessor {
  constructor(options) {
    super();
    this.ratio = sampleRate / options.processorOptions.targetRate;
    this.buffer = [];
    this.pos = 0;
    this.chunk = options.processorOptions.targetRate / 10; // 100 ms
  }
  process(inputs) {
    const input = inputs[0] && inputs[0][0];
    if (!input) return true;
    // Linear-interpolation resampler (adequate for speech recognition).
    while (this.pos < input.length) {
      const i = Math.floor(this.pos);
      const frac = this.pos - i;
      const a = input[i];
      const b = i + 1 < input.length ? input[i + 1] : a;
      this.buffer.push(a + (b - a) * frac);
      this.pos += this.ratio;
    }
    this.pos -= input.length;
    if (this.buffer.length >= this.chunk) {
      const out = new Int16Array(this.buffer.length);
      let peak = 0;
      for (let j = 0; j < this.buffer.length; j++) {
        const s = Math.max(-1, Math.min(1, this.buffer[j]));
        peak = Math.max(peak, Math.abs(s));
        out[j] = s < 0 ? s * 0x8000 : s * 0x7fff;
      }
      this.port.postMessage({ pcm: out.buffer, peak }, [out.buffer]);
      this.buffer = [];
    }
    return true;
  }
}
registerProcessor("pcm-capture", PcmCapture);
`;

export interface MicStream {
  stop: () => void;
}

export async function startMicPcm(
  onChunk: (pcm: ArrayBuffer, level: number) => void,
  targetRate = 16_000,
): Promise<MicStream> {
  const media = await navigator.mediaDevices.getUserMedia({
    audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
  });
  const ctx = new AudioContext();
  const url = URL.createObjectURL(new Blob([WORKLET], { type: "application/javascript" }));
  try {
    await ctx.audioWorklet.addModule(url);
  } finally {
    URL.revokeObjectURL(url);
  }
  const source = ctx.createMediaStreamSource(media);
  const node = new AudioWorkletNode(ctx, "pcm-capture", { processorOptions: { targetRate } });
  node.port.onmessage = (e: MessageEvent<{ pcm: ArrayBuffer; peak: number }>) => onChunk(e.data.pcm, e.data.peak);
  source.connect(node);
  // Keep the graph pulling audio without playing it back.
  const sink = ctx.createGain();
  sink.gain.value = 0;
  node.connect(sink).connect(ctx.destination);
  return {
    stop: () => {
      node.port.onmessage = null;
      source.disconnect();
      node.disconnect();
      media.getTracks().forEach((t) => t.stop());
      void ctx.close();
    },
  };
}
