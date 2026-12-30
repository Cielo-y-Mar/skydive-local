class MicFrames extends AudioWorkletProcessor {
  constructor() {
    super();
    this.block=new Float32Array(800);
    this.used=0;
  }
  process(inputs) {
    const channel=inputs[0]?.[0];
    if(channel) for(const x of channel) {
      this.block[this.used++]=x;
      if(this.used===800) {
        this.port.postMessage(this.block);
        this.used=0;
      }
    }
    return true;
  }
}
registerProcessor("skydive-mic",MicFrames);
