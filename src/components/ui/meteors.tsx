import { cn } from "@/lib/utils";

/** A stable pseudo-random number in [0, 1) for a pair of integers (pure, so safe in render). */
function noise(a: number, b: number): number {
  const x = Math.sin(a * 12.9898 + b * 78.233) * 43758.5453;
  return x - Math.floor(x);
}

export const Meteors = ({
  number,
  className,
}: {
  number?: number;
  className?: string;
}) => {
  const meteors = new Array(number || 20).fill(true);
  return (
    <>
      {meteors.map((_, idx) => (
        <span
          key={"meteor" + idx}
          className={cn(
            "pointer-events-none animate-meteor-effect absolute top-1/2 left-1/2 h-0.5 w-0.5 rounded-[9999px] bg-primary shadow-[0_0_0_1px_#ffffff10] rotate-[215deg]",
            "before:content-[''] before:absolute before:top-1/2 before:transform before:-translate-y-[50%] before:w-[50px] before:h-[1px] before:bg-gradient-to-r before:from-primary before:to-transparent",
            className
          )}
          style={{
            top: Math.floor(noise(idx, 1) * 100) + "%",
            left: Math.floor(noise(idx, 2) * 100) + "%",
            animationDelay: noise(idx, 3) * (0.8 - 0.2) + 0.2 + "s",
            animationDuration: Math.floor(noise(idx, 4) * (4 - 1) + 1) + "s",
          }}
        ></span>
      ))}
    </>
  );
};
