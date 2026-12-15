// Illustrations live in src/assets, so Astro can make smaller copies when it builds the site.
import type { ImageMetadata } from 'astro';

const files = import.meta.glob<{ default: ImageMetadata }>('../assets/illustrations/*.jpg', { eager: true });

export function picture(slug: string): ImageMetadata {
	const file = files[`../assets/illustrations/${slug}.jpg`];
	if (!file) throw new Error(`${slug} has an illustration on record, but src/assets/illustrations/${slug}.jpg is missing.`);
	return file.default;
}
