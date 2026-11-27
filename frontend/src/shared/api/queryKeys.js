export const queryKeys = {
  user: (userId) => ['user', userId],
  treatments: (userId) => ['user', userId, 'treatments'],
  today: (userId, date) => ['user', userId, 'today', date],
  todayRoot: (userId) => ['user', userId, 'today'],
  doses: (userId, date) => ['user', userId, 'doses', date],
  dosesRoot: (userId) => ['user', userId, 'doses'],
  upcoming: (userId) => ['user', userId, 'upcoming'],
}
