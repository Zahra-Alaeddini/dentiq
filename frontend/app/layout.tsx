import type { Metadata, Viewport } from "next";
import { I18nProvider } from "@/lib/i18n";
import "./globals.css";

export const metadata: Metadata = {
  title: "Dental AI — Clinical Decision Support",
  description:
    "Precision dental triage for Oman & Gulf: multilingual CDS, photo protocol, clinic referral, clinician share links. Not a medical diagnosis.",
  manifest: "/manifest.json",
  applicationName: "Dental AI",
};

export const viewport: Viewport = {
  themeColor: "#07050f",
  width: "device-width",
  initialScale: 1,
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className="dark">
      <body className="min-h-screen bg-void text-snow antialiased selection:bg-violet-500/30">
        <I18nProvider>{children}</I18nProvider>
      </body>
    </html>
  );
}
