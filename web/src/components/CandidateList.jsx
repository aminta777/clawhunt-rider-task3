import { useCallback, useEffect, useState } from 'react'
import { Button, Card, Input, Select, Space, Table, Tag, Upload, message } from 'antd'
import { UploadOutlined } from '@ant-design/icons'
import CandidateDetail from './CandidateDetail'
import { api } from '../api'

const STATUS_LABEL = {
  new: '新建', collecting: '收集中', complete: '已完成', booked: '已预约',
  interviewed: '已面试', hired: '已入职', rejected: '不合适', handoff: '转人工',
}
const STATUS_COLOR = {
  new: 'default', collecting: 'processing', complete: 'success', booked: 'blue',
  interviewed: 'purple', hired: 'green', rejected: 'red', handoff: 'orange',
}

export default function CandidateList() {
  const [rows, setRows] = useState([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(false)
  const [filters, setFilters] = useState({ status: '', source_channel: '', station_id: '', q: '' })
  const [stations, setStations] = useState([])
  const [selectedId, setSelectedId] = useState(null)
  const [drawerOpen, setDrawerOpen] = useState(false)
  const [importing, setImporting] = useState(false)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const data = await api.listCandidates({
        status: filters.status || undefined,
        source_channel: filters.source_channel || undefined,
        station_id: filters.station_id || undefined,
        q: filters.q || undefined,
        limit: 50,
      })
      setRows(data.items)
      setTotal(data.total)
    } catch (e) {
      message.error(e.message)
    } finally {
      setLoading(false)
    }
  }, [filters])

  useEffect(() => { load() }, [load])

  useEffect(() => {
    api.listStations().then(setStations).catch(() => setStations([]))
  }, [])

  const openDetail = (id) => {
    setSelectedId(id)
    setDrawerOpen(true)
  }

  const doImport = async (file) => {
    setImporting(true)
    try {
      const r = await api.importLeadsFile(file)
      message.success(`导入完成：共 ${r.total} 条，去重后新增 ${r.imported} 条，重复 ${r.duplicates} 条`)
      load()
    } catch (e) {
      message.error(e.message)
    } finally {
      setImporting(false)
    }
    return false // prevent Upload's own request
  }

  const columns = [
    { title: '姓名', dataIndex: 'name_masked', key: 'name' },
    { title: '手机号', dataIndex: 'phone_masked', key: 'phone' },
    { title: '来源', dataIndex: 'source_channel', key: 'channel' },
    {
      title: '意向站点', dataIndex: 'station_id', key: 'station',
      render: (sid) => stations.find((s) => s.id === sid)?.name || sid || '—',
    },
    {
      title: '状态', dataIndex: 'status', key: 'status',
      render: (s) => <Tag color={STATUS_COLOR[s]}>{STATUS_LABEL[s] || s}</Tag>,
    },
    { title: '意向度', dataIndex: 'intent_score', key: 'intent', render: (v) => v ?? '—' },
    {
      title: '操作', key: 'action',
      render: (_, r) => <Button type="link" onClick={() => openDetail(r.id)}>详情</Button>,
    },
  ]

  return (
    <Card title={`我的候选人（共 ${total} 人，手机号默认掩码）`} size="small">
      <Space wrap style={{ marginBottom: 12 }}>
        <Select
          placeholder="状态"
          allowClear
          style={{ width: 130 }}
          value={filters.status || undefined}
          onChange={(v) => setFilters({ ...filters, status: v || '' })}
          options={Object.entries(STATUS_LABEL).map(([value, label]) => ({ value, label }))}
        />
        <Select
          placeholder="来源"
          allowClear
          style={{ width: 120 }}
          value={filters.source_channel || undefined}
          onChange={(v) => setFilters({ ...filters, source_channel: v || '' })}
          options={['微信', '抖音', '百度', '线下', '转介绍'].map((c) => ({ value: c, label: c }))}
        />
        <Select
          placeholder="意向站点"
          allowClear
          style={{ width: 150 }}
          value={filters.station_id || undefined}
          onChange={(v) => setFilters({ ...filters, station_id: v || '' })}
          options={stations.map((s) => ({ value: s.id, label: s.name }))}
        />
        <Input.Search
          placeholder="搜索掩码姓名 / 手机号"
          allowClear
          style={{ width: 220 }}
          value={filters.q}
          onChange={(e) => setFilters({ ...filters, q: e.target.value })}
          onSearch={load}
        />
        <Upload beforeUpload={doImport} showUploadList={false} accept=".csv,.xlsx">
          <Button icon={<UploadOutlined />} loading={importing}>导入线索 CSV / Excel</Button>
        </Upload>
      </Space>
      <Table
        rowKey="id"
        columns={columns}
        dataSource={rows}
        loading={loading}
        pagination={{ pageSize: 20, total, showSizeChanger: false }}
      />
      <CandidateDetail
        candidateId={selectedId}
        open={drawerOpen}
        onClose={() => setDrawerOpen(false)}
        onChanged={load}
      />
    </Card>
  )
}
