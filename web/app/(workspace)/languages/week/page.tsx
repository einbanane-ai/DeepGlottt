import { Suspense } from 'react'
import WeeklyReview from '@/features/languages/components/WeeklyReview'

export default function WeeklyReviewPage() {
  return (
    <Suspense>
      <WeeklyReview />
    </Suspense>
  )
}
