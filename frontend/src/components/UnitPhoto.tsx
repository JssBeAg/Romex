"use client";

import { useProtectedImage } from "@/lib/useProtectedImage";

type Props = {
  photoUrl?: string | null; // API path of the photo; without one a neutral truck icon is shown
  previewUrl?: string | null; // a local address (a file just chosen, not saved yet); wins over photoUrl
  size?: "sm" | "lg";
  // Only when the picture stands alone. By default it is decorative: the economic number is written next to it.
  label?: string;
};

// The photo of a unit or, without one (or while it loads), a neutral truck icon in a box.
export default function UnitPhoto({ photoUrl, previewUrl, size = "sm", label }: Props) {
  const src = useProtectedImage(photoUrl);
  const shown = previewUrl ?? src;
  const a11y = label ? { role: "img", "aria-label": label } : { "aria-hidden": true };
  return (
    <span className={`unit-photo unit-photo-${size}`} {...a11y}>
      {shown ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={shown} alt="" />
      ) : (
        <svg viewBox="0 0 24 24" width="60%" height="60%" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" focusable="false">
          <path d="M2 6.5h11v9.5H2z" />
          <path d="M13 9.5h4.2l3.3 3.6V16H13" />
          <circle cx="6.5" cy="17.5" r="1.9" />
          <circle cx="16.5" cy="17.5" r="1.9" />
        </svg>
      )}
    </span>
  );
}
