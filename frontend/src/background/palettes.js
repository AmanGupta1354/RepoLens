// The colours of the background in each theme, as "red, green, blue". On a dark page light adds up, as real light does.
// On a light page that would be invisible, so there the comets are drawn like ink.
export const PALETTES = {
  dark: {
    blend: 'lighter',
    network: '190, 176, 162',
    comets: { main: '244, 206, 170', second: '240, 180, 41', rare: '255, 138, 126' },
    core: '255, 252, 246',
    silk: { thread: '190, 150, 116', shine: '255, 224, 194', strength: 0.3, glow: 0.55 },
  },
  eclipse: {
    blend: 'lighter',
    network: '214, 194, 168',
    comets: { main: '255, 196, 104', second: '255, 226, 178', rare: '255, 150, 138' },
    core: '255, 250, 236',
    silk: { thread: '176, 132, 88', shine: '255, 206, 132', strength: 0.26, glow: 0.42 },
  },
  light: {
    blend: 'source-over',
    network: '96, 84, 72',
    comets: { main: '150, 104, 62', second: '176, 128, 30', rare: '190, 74, 58' },
    core: '92, 58, 30',
    silk: { thread: '176, 154, 132', shine: '255, 253, 247', strength: 0.5, glow: 2 },
  },
}
