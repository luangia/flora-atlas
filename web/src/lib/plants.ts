// Reads the files written by `make export`, when the site is built.
import { existsSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { publicDir } from 'astro:config/server';
import type { Atlas, Plant, Source } from '../generated/contract';

const FORMAT = 1;
const folder = join(fileURLToPath(publicDir), 'atlas');

function read<T extends { format: number }>(file: string): T {
	const path = join(folder, file);
	if (!existsSync(path)) throw new Error(`${path} is missing. Run \`make export\` first.`);
	const data = JSON.parse(readFileSync(path, 'utf8')) as T;
	if (data.format !== FORMAT) {
		throw new Error(`${file} has format ${data.format}, but the website expects ${FORMAT}.`);
	}
	return data;
}

export const atlas = () => read<Atlas>('atlas.json');
export const plant = (slug: string) => read<Plant>(`plants/${slug}.json`);

/** The plant's own sources, then the map's, without repeats. */
export function allSources(p: Plant): Source[] {
	const own = new Set(p.sources.map((s) => s.key));
	return [...p.sources, ...atlas().map_sources.filter((s) => !own.has(s.key))];
}
