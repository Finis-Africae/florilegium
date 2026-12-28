// One light look. Ink on white paper; color comes from the subjects, not from the buttons.
export const color = {
  paper: '#ffffff', ink: '#1a1a1f', text: '#35353d', soft: '#686872', line: '#e4e4ea', wash: '#f4f4f7', alarm: '#b3261e',
};

// One pigment for each of arXiv's eight subject groups: `petal` draws, `deep` is dark enough for text.
export const pigment: Record<string, { petal: string; light: string; deep: string }> = {
  Physics: { petal: '#3f63d6', light: '#a9bbf4', deep: '#2b48a8' },
  Mathematics: { petal: '#8a4bb8', light: '#d0b0e6', deep: '#6c3497' },
  'Computer Science': { petal: '#dc3d30', light: '#f5aaa3', deep: '#b3271c' },
  'Quantitative Biology': { petal: '#2f8f5b', light: '#a3d6ba', deep: '#1f6d43' },
  'Quantitative Finance': { petal: '#e0a100', light: '#f7dc8f', deep: '#856000' },
  Statistics: { petal: '#12889a', light: '#99d3dc', deep: '#0c6977' },
  'Electrical Engineering and Systems Science': { petal: '#ea6d1f', light: '#f9c19d', deep: '#a84709' },
  Economics: { petal: '#d8437f', light: '#f3aac6', deep: '#ab2a5f' },
};
export const pigmentOf = (group?: string) => pigment[group ?? ''] ?? pigment.Physics;

export const font = {
  read: 'Florilegium-Regular', italic: 'Florilegium-Italic', title: 'Florilegium-SemiBold', // see assets/fonts/build.py
};
export const COLUMN = 640; // the widest a line of text gets on a large screen
