let supported: boolean | null = null;

/** Whether this browser can draw the 3D body; if not, a message says so. */
export function hasWebGL(): boolean {
  if (supported !== null) return supported;
  try {
    const canvas = document.createElement('canvas');
    supported = Boolean(canvas.getContext('webgl2') ?? canvas.getContext('webgl'));
  } catch {
    supported = false;
  }
  return supported;
}
