import type { Metadata } from 'next';
import './globals.css';
import FeedbackWidget from '@/components/FeedbackWidget';
import CampusThemeSync from '@/components/CampusThemeSync';

export const metadata: Metadata = {
  title: 'CampusEra · ApplyPilot AI — Campus Companion & Automated Job Agent',
  description: 'Clean campus community & automated 3-mode AI job application platform built for GEHU & university students.',
  keywords: ['CampusEra', 'ApplyPilot AI', 'Job Automation', 'Resume ATS', 'Hill Talks'],
  openGraph: {
    title: 'CampusEra · ApplyPilot AI',
    description: 'Automate job applications in Total Automation, Semi Mode, or Total Control.',
    siteName: 'CampusEra · ApplyPilot AI',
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
        <link rel="icon" type="image/svg+xml" href="/icon.svg" />
      </head>
      <body>
        <CampusThemeSync />
        {children}
        <FeedbackWidget />
      </body>
    </html>
  );
}
