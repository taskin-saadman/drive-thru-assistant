// Turns mic audio at the device's own rate into 16 kHz int16 chunks.

const OUTPUT_RATE = 16000;
const CHUNK = 512; // 32 ms, the frame size the server's speech detector uses
const HALF = 32; // filter taps on each side of a sample

// Windowed-sinc low-pass. Without it, sound above 8 kHz would fold into the speech.
function lowPass(rate) {
  const cutoff = Math.min(7200, 0.45 * rate) / rate;
  const taps = new Float32Array(2 * HALF + 1);
  let sum = 0;
  for (let i = -HALF; i <= HALF; i++) {
    const sinc = i === 0 ? 2 * cutoff : Math.sin(2 * Math.PI * cutoff * i) / (Math.PI * i);
    const window = 0.54 + 0.46 * Math.cos((Math.PI * i) / HALF);
    taps[i + HALF] = sinc * window;
    sum += taps[i + HALF];
  }
  return taps.map((tap) => tap / sum);
}

class MicProcessor extends AudioWorkletProcessor {
  constructor() {
    super();
    this.taps = lowPass(sampleRate);
    this.step = sampleRate / OUTPUT_RATE;
    this.input = new Float32Array(HALF);
    this.position = HALF; // where the next output sample falls in `input`
    this.chunk = new Int16Array(CHUNK);
    this.filled = 0;
  }

  filtered(center) {
    let sum = 0;
    for (let i = 0; i < this.taps.length; i++) {
      sum += this.taps[i] * this.input[center - HALF + i];
    }
    return sum;
  }

  process(inputs) {
    const block = inputs[0][0];
    if (!block) return true;
    const joined = new Float32Array(this.input.length + block.length);
    joined.set(this.input);
    joined.set(block, this.input.length);
    this.input = joined;

    while (Math.floor(this.position) + 1 + HALF < this.input.length) {
      const before = Math.floor(this.position);
      const part = this.position - before;
      let sample = this.filtered(before);
      if (part > 0) sample += part * (this.filtered(before + 1) - sample);
      this.push(sample);
      this.position += this.step;
    }
    const used = Math.min(Math.floor(this.position) - HALF, this.input.length);
    this.input = this.input.slice(used);
    this.position -= used;
    return true;
  }

  push(sample) {
    this.chunk[this.filled++] = Math.max(-1, Math.min(1, sample)) * 32767;
    if (this.filled === CHUNK) {
      this.port.postMessage(this.chunk.buffer, [this.chunk.buffer]);
      this.chunk = new Int16Array(CHUNK);
      this.filled = 0;
    }
  }
}

registerProcessor("mic", MicProcessor);
