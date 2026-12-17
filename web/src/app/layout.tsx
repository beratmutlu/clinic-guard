import type { Metadata } from "next";
import { Atkinson_Hyperlegible_Next, IBM_Plex_Sans, Cormorant_Garamond } from "next/font/google";
import "./globals.css";

/* Atkinson Hyperlegible was drawn for readers with low vision: the right voice for a patient-safety tool.
   It has no Cyrillic and its zero is slashed, so Plex Sans covers Russian and the monitor digits. */
const sans = Atkinson_Hyperlegible_Next({
  variable: "--font-atkinson",
  subsets: ["latin", "latin-ext"],
  weight: ["400", "500", "600", "700"],
});

const cyrillic = IBM_Plex_Sans({
  variable: "--font-plex-sans",
  subsets: ["latin", "cyrillic"],
  weight: ["400", "500", "600"],
});

/* Headlines in a high-contrast serif: the voice of aesthetic medicine, kept to display sizes only. */
const display = Cormorant_Garamond({
  variable: "--font-display",
  subsets: ["latin", "latin-ext", "cyrillic"],
  weight: ["500", "600", "700"],
});

export const metadata: Metadata = {
  title: "ClinicGuard · Check a clinic before you book",
  description:
    "Independent pre-booking safety check for cosmetic surgery abroad: government registries, accreditation, " +
    "malpractice news and patient complaints, with a source for every claim.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`${sans.variable} ${cyrillic.variable} ${display.variable} h-full`}>
      <body className="min-h-full flex flex-col">{children}</body>
    </html>
  );
}
