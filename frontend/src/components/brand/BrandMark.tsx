type BrandMarkProps = {
  className?: string
}

export function BrandMark({ className }: BrandMarkProps) {
  return (
    <svg
      viewBox="0 0 32 32"
      className={className}
      aria-hidden="true"
      fill="none"
    >
      <rect
        x="4"
        y="3"
        width="17"
        height="23"
        rx="2"
        stroke="currentColor"
        strokeWidth="1.6"
      />
      <path d="M15 3.8V9h5.2" stroke="currentColor" strokeWidth="1.6" />
      <path
        d="M8 12.5h8M8 16.5h5.5"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinecap="round"
      />
      <circle cx="23" cy="23" r="6" fill="#0F766E" />
      <path
        d="M20.2 23.1 22.1 25l3.6-4.1"
        stroke="white"
        strokeWidth="1.6"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  )
}
