import { useCallback, useEffect, useState } from 'react'
import { Button, Card, DatePicker, Radio, Space, Table, Tag, message } from 'antd'
import dayjs from 'dayjs'
import { api } from '../api'

export default function ScheduleView() {
  const [view, setView] = useState('day')
  const [date, setDate] = useState(dayjs())
  const [days, setDays] = useState([])
  const [loading, setLoading] = useState(false)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const data = await api.getSchedule({
        view,
        date: date.format('YYYY-MM-DDTHH:mm:ss'),
      })
      setDays(data)
    } catch (e) {
      message.error(e.message)
    } finally {
      setLoading(false)
    }
  }, [view, date])

  useEffect(() => { load() }, [load])

  const columns = [
    {
      title: '时间', dataIndex: 'slot_start', key: 'slot',
      render: (v) => dayjs(v).format('HH:mm'),
    },
    { title: '候选人', dataIndex: 'candidate_name_masked', key: 'name' },
    { title: '手机号', dataIndex: 'candidate_phone_masked', key: 'phone' },
    {
      title: '状态', dataIndex: 'status', key: 'status',
      render: (s) => <Tag color={s === 'booked' ? 'blue' : 'default'}>{s === 'booked' ? '已预约' : s}</Tag>,
    },
    {
      title: '操作', key: 'action',
      render: (_, r) => (
        <Button
          type="link"
          danger
          onClick={async () => {
            try {
              await api.cancelBooking(r.id)
              message.success('预约已取消，名额已释放')
              load()
            } catch (e) {
              message.error(e.message)
            }
          }}
        >
          取消
        </Button>
      ),
    },
  ]

  return (
    <Card title="面试日程" size="small">
      <Space style={{ marginBottom: 12 }}>
        <Radio.Group value={view} onChange={(e) => setView(e.target.value)} buttonStyle="solid">
          <Radio.Button value="day">日视图</Radio.Button>
          <Radio.Button value="week">周视图</Radio.Button>
        </Radio.Group>
        <DatePicker value={date} onChange={(d) => d && setDate(d)} />
        <Button onClick={load}>刷新</Button>
      </Space>
      {days.map((d) => (
        <div key={d.date} style={{ marginBottom: 16 }}>
          <h4 style={{ margin: '8px 0' }}>
            {d.date}（{dayjs(d.date).format('dddd')}）· {d.bookings.length} 场面试
          </h4>
          <Table
            rowKey="id"
            size="small"
            columns={columns}
            dataSource={d.bookings}
            loading={loading}
            pagination={false}
            locale={{ emptyText: '当日无面试' }}
          />
        </div>
      ))}
    </Card>
  )
}
