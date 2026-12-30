import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Smart LLM Gateway",
  description: "Unified LLM gateway playground and real-time metrics dashboard",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" className="dark">
      <body className="min-h-screen antialiased">{children}</body>
    </html>
  );
}
