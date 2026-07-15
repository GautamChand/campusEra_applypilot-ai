import type { Metadata } from 'next';
import './globals.css';

export const metadata: Metadata = {
  title: 'Hill Talks — Graphic Era Hill University',
  description: 'College ecosystem platform for Graphic Era Hill University. Connect, share, find jobs, and navigate campus.',
  keywords: ['Graphic Era', 'Hill University', 'college', 'social media', 'campus', 'GEHU'],
  openGraph: {
    title: 'Hill Talks',
    description: 'College ecosystem platform for Graphic Era Hill University',
    siteName: 'Hill Talks',
    type: 'website',
  },
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <head>
        <meta name="viewport" content="width=device-width, initial-scale=1" />
        <link rel="icon" href="/favicon.ico" />
      </head>
      <body>
        {children}
      </body>
    </html>
  );
}
