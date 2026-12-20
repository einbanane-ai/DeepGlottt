'use client'
import { useTranslation } from 'react-i18next'
import { NavigationRow, OverviewRow, Section } from './NavigationPrimitives'
import { PersonalizationShelfIcon } from './ShelfIcons'
import {
  PERSONALIZATION_GROUPS,
  visibleGroups,
  type DashboardGroup,
} from '@/components/space/dashboard-groups'
import { useCapabilityFilter } from '@/features/capabilities/useCapabilityCatalog'

function Shelf({ groups, titled }: { groups: DashboardGroup[]; titled: boolean }) {
  const { t, i18n } = useTranslation()
  const available = useCapabilityFilter()
  const zh = i18n.language.startsWith('zh')
  return visibleGroups(groups, available).map(group => {
    const rows = group.items.map(row => (
      <NavigationRow key={row.key} href={row.href} label={zh ? row.title.zh : t(row.title.en)} icon={row.icon} />
    ))
    return titled ? (
      <Section key={group.label.en} title={zh ? group.label.zh : t(group.label.en)}>
        {rows}
      </Section>
    ) : (
      <div key={group.label.en} className="dt-navigation-section">
        {rows}
      </div>
    )
  })
}


/** What travels with the account into every workspace. */
export function PersonalizationNavigation() {
  const { t } = useTranslation()
  return (
    <>
      <OverviewRow href="/personalization" label={t('navigation.allPersonalization')} icon={PersonalizationShelfIcon} />
      <Shelf groups={PERSONALIZATION_GROUPS} titled={false} />
    </>
  )
}
