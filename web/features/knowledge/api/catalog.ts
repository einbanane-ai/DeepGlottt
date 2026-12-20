/** Knowledge bases were removed from this app; chat still asks for the list, which is always empty. */
export interface KnowledgeBaseSummary {
  id?: string
  name: string
  is_default?: boolean
  status?: string
  available?: boolean
  metadata?: Record<string, unknown>
  statistics?: Record<string, unknown>
}

export async function listKnowledgeBases(_options?: { force?: boolean; library?: boolean }): Promise<KnowledgeBaseSummary[]> {
  return []
}
