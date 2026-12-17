import type { Metadata } from 'next';
import './globals.css';
import FeedbackWidget from '@/components/FeedbackWidget';

export const metadata: Metadata = {
  title: 'ApplyPilot AI — Automated Job Application Platform',
  description: 'Apply to jobs across portals in Total Automation, Semi Mode, or Total Control with resume ATS matching.',
  keywords: ['AI Job Agent', 'Job Automation', 'Resume ATS', 'Career Platform', 'Hill Talks'],
  openGraph: {
    title: 'ApplyPilot AI',
    description: 'Apply to jobs on autopilot — Total Automation, Semi Mode, or Total Control',
    siteName: 'ApplyPilot AI',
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
        <FeedbackWidget />
      </body>
    </html>
  );
}
