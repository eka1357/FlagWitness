import type { Metadata } from "next";
import { MotionProvider } from "@/components/ui/MotionProvider";
import "./globals.css";

export const metadata: Metadata = {
  title: "FlagWitness — Prove It Before You Flip It",
  description:
    "AI-assisted, evidence-driven feature flag change review for Flagsmith with executable witnesses, verified alternatives, human approval, and rollback.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body>
        <MotionProvider>{children}</MotionProvider>
      </body>
    </html>
  );
}
