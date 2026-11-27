import { expect, test } from 'vitest'

import { queryKeys } from './queryKeys'

test('scopes medical query keys by user', () => {
  expect(queryKeys.today('alice', '2026-10-03')).not.toEqual(queryKeys.today('bob', '2026-10-03'))
  expect(queryKeys.doses('alice', '2026-10-03')).toEqual(['user', 'alice', 'doses', '2026-10-03'])
})
