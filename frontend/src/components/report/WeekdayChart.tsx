import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'

const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
const FULL_DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']

// Brand colours (src/index.css): teal bars with the best day in coral, ink-muted axis text, line gridlines.
const TEAL = '#0E9E93'
const CORAL = '#F0541F'
const TEAL_SOFT = '#E3F7F5'
const AXIS_TEXT = '#5B6472'
const GRID = '#E5E7EB'

function tasks(count: number) {
  return `${count} ${count === 1 ? 'task' : 'tasks'}`
}

/** Tasks completed on each weekday (Monday first), as bars, with a table for screen readers. */
export function WeekdayChart({ counts }: { counts: number[] }) {
  const data = DAYS.map((day, index) => ({ day, full: FULL_DAYS[index], count: counts[index] ?? 0 }))
  const most = Math.max(...data.map((point) => point.count))

  return (
    <>
      <div className="h-56 w-full" aria-hidden="true">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} margin={{ top: 8, right: 4, bottom: 0, left: -12 }} accessibilityLayer={false}>
            <CartesianGrid vertical={false} stroke={GRID} />
            <XAxis dataKey="day" tickLine={false} axisLine={{ stroke: GRID }} tick={{ fill: AXIS_TEXT, fontSize: 12 }} />
            <YAxis
              allowDecimals={false}
              tickLine={false}
              axisLine={false}
              width={40}
              tick={{ fill: AXIS_TEXT, fontSize: 12 }}
            />
            <Tooltip
              cursor={{ fill: TEAL_SOFT }}
              content={({ active, payload }) => {
                const point = active ? payload?.[0]?.payload : undefined
                if (!point) return null
                return (
                  <div className="rounded-md border border-border bg-card px-2.5 py-1.5 text-sm shadow-sm">
                    <span className="font-medium">{point.full}</span>: {tasks(point.count)} completed
                  </div>
                )
              }}
            />
            <Bar dataKey="count" fill={TEAL} radius={[4, 4, 0, 0]} maxBarSize={24} isAnimationActive={false}>
              {data.map((point) => (
                <Cell key={point.day} fill={most > 0 && point.count === most ? CORAL : TEAL} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
      <table className="sr-only">
        <caption>Tasks completed on each day of the week</caption>
        <tbody>
          {data.map((point) => (
            <tr key={point.day}>
              <th scope="row">{point.full}</th>
              <td>{point.count}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  )
}
