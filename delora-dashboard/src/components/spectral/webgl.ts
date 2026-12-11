/** True when the browser can create a WebGL context (false in jsdom and on blocked GPUs). */
export function hasWebGL(): boolean {
  try {
    const canvas = document.createElement("canvas");
    return (canvas.getContext("webgl2") ?? canvas.getContext("webgl")) !== null;
  } catch {
    return false;
  }
}
