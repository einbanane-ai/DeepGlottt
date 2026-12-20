import { Suspense } from 'react'
import { notFound } from 'next/navigation'
import LanguagePage from '@/features/languages/components/LanguagePage'
import { isLangCode } from '@/features/languages/api'

export default async function LanguageRoute({ params }: { params: Promise<{ lang: string }> }) {
  const { lang } = await params
  if (!isLangCode(lang)) notFound()
  return (
    <Suspense>
      <LanguagePage lang={lang} />
    </Suspense>
  )
}
