import './style.css';

export const metadata = {
  title: 'Aegis Omega | AI On-Call Command Center',
  description: 'Evidence-first incident detection, bounded repair, verification gates, and recovery proof',
};

export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
