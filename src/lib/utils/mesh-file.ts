export type MeshType = 'txt' | 'e' | 'gcode' | 'kuka';

export const MESH_EXTENSIONS = '.txt,.e,.g,.gcode,.src';

/** The discretization type of an uploaded mesh file (`discType`), or null if it isn't a mesh. */
export function meshTypeFromFilename(name: string): MeshType | null {
  const ext = name.toLowerCase().split('.').pop();
  if (!name.includes('.')) return null;
  if (ext === 'txt') return 'txt';
  if (ext === 'e' || ext === 'g') return 'e';
  if (ext === 'gcode') return 'gcode';
  if (ext === 'src') return 'kuka';
  return null;
}
