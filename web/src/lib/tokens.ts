// The atlas's colours, in one place. The page, the legend and the map all read them from here.
// A test checks that every text colour is readable on both papers.
export const colors = {
	paper: '#f5f0e6',
	'paper-deep': '#eae2d0',
	// For words.
	ink: '#2a2723',
	'ink-soft': '#5b5248',
	forest: '#3f5a45',
	'terracotta-dark': '#8c4a2c',
	'ochre-dark': '#75591f',
	// For fills and lines only: too pale for words.
	terracotta: '#a9603f',
	water: '#c8d2cf',
	'water-line': '#9fb3b1',
	land: '#f5f0e6',
	rule: '#8a7a66',
	'rule-soft': '#d3c8b2',
} as const;

export const textColors = ['ink', 'ink-soft', 'forest', 'terracotta-dark', 'ochre-dark'] as const;

/** How strongly the map and its legend fill each kind of area. */
export const opacity = { supported: 0.65, uncertain: 0.22, recorded: 0.2 };

export const cssVariables = () =>
	`:root{${Object.entries(colors).map(([name, value]) => `--${name}:${value}`).join(';')};${Object.entries(opacity).map(([name, value]) => `--fill-${name}:${value * 100}%`).join(';')}}`;
