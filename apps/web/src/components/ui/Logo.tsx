"use client";

interface FlagWitnessLogoProps {
  size?: number;
}

/** Original geometric SVG mark: two flag strokes forming a witness checkmark. */
export function FlagWitnessLogo({ size = 24 }: FlagWitnessLogoProps) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 28 28"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      aria-hidden="true"
    >
      <rect width="28" height="28" rx="6" fill="#142033" />
      <path
        d="M7.5 21V7.5H19.5L16.5 11.75L19.5 16H11.5"
        stroke="#FFFFFF"
        strokeWidth="2.1"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M11.5 17.25L14.5 20.25L21 13.75"
        stroke="#6FA0FF"
        strokeWidth="2.3"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}
