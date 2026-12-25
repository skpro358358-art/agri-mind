import type { Metadata } from "next";
import Link from "next/link";
import type { ReactNode } from "react";

import "./globals.css";

export const metadata: Metadata = { title: "Agri Mind admin" };
const NAV = [["/", "Data sources"], ["/aliases/", "Market names"], ["/policy/", "Policy events"], ["/models/", "Models"],
             ["/notifications/", "Notifications"], ["/commodities/", "Commodities"], ["/importer-rules/", "Importer rules"]];

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>
        <nav>{NAV.map(([href, label]) => <Link key={href} href={href}>{label}</Link>)}</nav>
        <main>{children}</main>
      </body>
    </html>
  );
}
