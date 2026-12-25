import type { Metadata } from "next";
import "@fontsource-variable/dm-sans/index.css";
import "@fontsource-variable/fraunces/index.css";
import { Frame } from "@/components/AppShell";
import "./globals.css";

export const metadata: Metadata = {
  title: "Café Growth Analyser",
  description: "Weekly café sales, menu performance and actions.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <Frame>{children}</Frame>
      </body>
    </html>
  );
}
