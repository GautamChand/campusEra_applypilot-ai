'use client';

import { useEffect } from 'react';
import { useRouter } from 'next/navigation';

export default function ProfileRedirectPage() {
  const router = useRouter();
  useEffect(() => { router.replace('/agent?tab=profile'); }, [router]);
  return null;
}
