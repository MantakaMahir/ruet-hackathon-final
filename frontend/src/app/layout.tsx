import type { Metadata, Viewport } from "next";
import "./globals.css";
import { AppFrame } from "@/components/app/frame";

export const metadata: Metadata = {
  title: { default: "Golden Hour", template: "%s | Golden Hour" },
  icons: { icon: "/static/icon.svg" },
};
export const viewport: Viewport = { themeColor: "#06303c" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <AppFrame>{children}</AppFrame>
      </body>
    </html>
  );
}
