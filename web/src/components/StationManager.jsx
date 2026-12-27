import { useCallback, useEffect, useState } from 'react'
import { Button, Card, Form, Input, InputNumber, Modal, Space, Table, message } from 'antd'
import { api } from '../api'

export default function StationManager() {
  const [stations, setStations] = useState([])
  const [quotas, setQuotas] = useState({})
  const [loading, setLoading] = useState(false)
  const [addOpen, setAddOpen] = useState(false)
  const [quotaModal, setQuotaModal] = useState(null) // station
  const [quotaForm] = Form.useForm()
  const [addForm] = Form.useForm()

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const list = await api.listStations()
      setStations(list)
      const q = {}
      for (const s of list) {
        q[s.id] = await api.listQuotas(s.id)
      }
      setQuotas(q)
    } catch (e) {
      message.error(e.message)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { load() }, [load])

  const addStation = async (values) => {
    try {
      await api.createStation(values)
      message.success('站点已创建')
      setAddOpen(false)
      addForm.resetFields()
      load()
    } catch (e) {
      message.error(e.message)
    }
  }

  const setQuota = async (values) => {
    try {
      await api.setQuota(quotaModal.id, values)
      message.success('名额已设置')
      setQuotaModal(null)
      load()
    } catch (e) {
      message.error(e.message)
    }
  }

  const columns = [
    { title: '站点', dataIndex: 'name', key: 'name' },
    { title: '城市', dataIndex: 'city', key: 'city' },
    { title: '区域', dataIndex: 'area', key: 'area' },
    { title: '默认每时段名额', dataIndex: 'open_quota', key: 'quota' },
    {
      title: '已设时段名额', key: 'quotas',
      render: (_, s) => {
        const list = quotas[s.id] || []
        if (!list.length) return '—'
        return list.map((q) => `${q.slot_start.slice(0, 16)}：${q.booked_count}/${q.total_quota}`).join('；')
      },
    },
    {
      title: '操作', key: 'action',
      render: (_, s) => (
        <Button type="link" onClick={() => {
          quotaForm.setFieldsValue({ total_quota: s.open_quota })
          setQuotaModal(s)
        }}>
          设置时段名额
        </Button>
      ),
    },
  ]

  return (
    <Card
      title="站点与名额管理"
      size="small"
      extra={<Button type="primary" onClick={() => setAddOpen(true)}>新增站点</Button>}
    >
      <Table rowKey="id" columns={columns} dataSource={stations} loading={loading} pagination={false} />
      <Modal title="新增站点" open={addOpen} onCancel={() => setAddOpen(false)} footer={null}>
        <Form form={addForm} layout="vertical" onFinish={addStation}>
          <Form.Item label="站点名称" name="name" rules={[{ required: true }]}><Input /></Form.Item>
          <Form.Item label="城市" name="city" initialValue="脱敏市"><Input /></Form.Item>
          <Form.Item label="区域" name="area"><Input /></Form.Item>
          <Form.Item label="纬度" name="lat" initialValue={30.0}><InputNumber step={0.01} /></Form.Item>
          <Form.Item label="经度" name="lng" initialValue={120.0}><InputNumber step={0.01} /></Form.Item>
          <Form.Item label="默认每时段名额" name="open_quota" initialValue={5}><InputNumber min={0} /></Form.Item>
          <Form.Item><Button type="primary" htmlType="submit">创建</Button></Form.Item>
        </Form>
      </Modal>
      <Modal
        title={quotaModal ? `设置时段名额 · ${quotaModal.name}` : '设置时段名额'}
        open={quotaModal !== null}
        onCancel={() => setQuotaModal(null)}
        footer={null}
      >
        <Form form={quotaForm} layout="vertical" onFinish={setQuota}>
          <Form.Item label="时段（ISO，例如 2026-12-28T09:00:00）" name="slot_start" rules={[{ required: true }]}>
            <Input />
          </Form.Item>
          <Form.Item label="总名额" name="total_quota" rules={[{ required: true }]}>
            <InputNumber min={0} />
          </Form.Item>
          <Form.Item><Button type="primary" htmlType="submit">保存</Button></Form.Item>
        </Form>
        <Space direction="vertical" style={{ marginTop: 12 }}>
          {(quotas[quotaModal?.id] || []).map((q) => (
            <span key={q.id}>{q.slot_start.slice(0, 16)}：已约 {q.booked_count} / 总 {q.total_quota}，剩余 {q.remaining}</span>
          ))}
        </Space>
      </Modal>
    </Card>
  )
}
