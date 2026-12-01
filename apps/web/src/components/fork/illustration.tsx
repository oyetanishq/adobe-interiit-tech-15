import type { ForkIllustration } from "@/lib/fork-illustrations";

export default function Illustration({ name, size = 52, className, loading }: {
	name: ForkIllustration;
	size?: number;
	className?: string;
	loading?: "eager" | "lazy";
}) {
	return (
		<img
			src={`/fork/growth/icons/${name}.webp`}
			alt=""
			width={size}
			height={size}
			className={className}
			decoding="async"
			loading={loading}
		/>
	);
}
