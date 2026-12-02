import type { Metadata } from "next";
import { Providers } from "@/components/providers";
import "./globals.css";
import "./research.css";
import "./fonts.generated.css";
export const metadata: Metadata = {
  title: { template: "%s · MolecuLens Nexus", default: "MolecuLens Nexus: A Human-Guided AI Platform for 3D Molecular Design and Adaptive Drug Discovery" }, description: "A human-guided AI platform for 3D molecular design and adaptive drug discovery.", robots: { index: false, follow: false }, icons: { icon: "/icon.png" }
};
export default function RootLayout({ children }: Readonly<{
  children: React.ReactNode;
}>) {
  return <html lang="en">

    <body>

      <Providers>

        {children}

      </Providers>

    </body>

  </html>;
}
