import { describe, expect, it } from 'vitest';
import { MESH_EXTENSIONS, meshTypeFromFilename } from '../../src/lib/utils/mesh-file';

describe('meshTypeFromFilename', () => {
  it('detects mesh types by extension', () => {
    expect(meshTypeFromFilename('plate.txt')).toBe('txt');
    expect(meshTypeFromFilename('plate.e')).toBe('e');
    expect(meshTypeFromFilename('plate.G')).toBe('e');
    expect(meshTypeFromFilename('part.v2.GCODE')).toBe('gcode');
  });

  it('recognizes KUKA programs', () => {
    expect(meshTypeFromFilename('Part.SRC')).toBe('kuka');
    expect(MESH_EXTENSIONS.split(',')).toContain('.src');
  });

  it('rejects everything else', () => {
    expect(meshTypeFromFilename('gcode')).toBeNull();
    expect(meshTypeFromFilename('mesh.g.ascii')).toBeNull();
    expect(meshTypeFromFilename('nodes.inp')).toBeNull();
  });
});
