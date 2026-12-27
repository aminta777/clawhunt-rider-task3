import { useEffect, useState } from 'react'
import {
  Alert, Button, Card, Descriptions, Divider, Drawer, Form, Input, Modal,
  Select, Space, Switch, Tag, Timeline, Typography, message,
} from 'antd'
import { api } from '../api'

const { Text, Paragraph } = Typography

const STATUS_LABEL = {
  new: '新建', collecting: '收集中', complete: '已完成', booked: '已预约',
  interviewed: '已面试', hired: '已入职', rejected: '不合适', handoff: '转人工',
}
const STATUS_COLOR = {
  new: 'default', collecting: 'processing', complete: 'success', booked: 'blue',
  interviewed: 'purple', hired: 'green', rejected: 'red', handoff: 'orange',
}
const JOB_TYPE_LABEL = { fulltime: '全职', parttime: '兼职', undecided: '未定' }
const HEALTH_LABEL = { none: '无', holding: '持有', processing: '办理中', unknown: '未知' }

// Candidate detail drawer: AI filing fields (editable, audited), eligibility
// pre-screening, conversation summary, and the three actions:
// confirm interview / handoff / mark unsuitable (reason required).
export default function CandidateDetail({ candidateId, open, onClose, onChanged }) {
  const [detail, setDetail] = useState(null)
  const [loading, setLoading] = useState(false)
  const [form] = Form.useForm()
  const [reasonModal, setReasonModal] = useState(null) // 'reject' | 'handoff' | null
  const [reason, setReason] = useState('')
  const [interviewModal, setInterviewModal] = useState(false)
  const [stations, setStations] = useState([])
  const [slot, setSlot] = useState('')
  const [stationId, setStationId] = useState('')
  const [phoneModal, setPhoneModal] = useState(false)
  const [phoneReason, setPhoneReason] = useState('')
  const [fullPhone, setFullPhone] = useState(null) // shown once, never cached

  const load = async () => {
    if (!candidateId) return
    setLoading(true)
    try {
      const d = await api.getCandidate(candidateId)
      setDetail(d)
      form.setFieldsValue({
        birth_ym: d.birth_ym, area_text: d.area_text, job_type: d.job_type,
        has_ebike: d.has_ebike, start_text: d.start_text,
        experience_text: d.experience_text, health_cert: d.health_cert,
        station_id: d.station_id, intent_score: d.intent_score, summary: d.summary,
      })
    } catch (e) {
      message.error(e.message)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    if (open) load()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, candidateId])

  const saveProfile = async (values) => {
    try {
      await api.updateCandidate(candidateId, values)
      message.success('已保存，修改已留痕')
      load()
      onChanged && onChanged()
    } catch (e) {
      message.error(e.message)
    }
  }

  const doStatus = async (status, reasonText) => {
    try {
      await api.changeStatus(candidateId, { status, reason: reasonText })
      message.success(status === 'rejected' ? '已标记不合适' : '已转人工跟进')
      setReasonModal(null)
      setReason('')
      load()
      onChanged && onChanged()
    } catch (e) {
      message.error(e.message)
    }
  }

  const openInterview = async () => {
    try {
      const list = await api.listStations()
      setStations(list)
      if (list.length) setStationId(list[0].id)
      setSlot('')
      setInterviewModal(true)
    } catch (e) {
      message.error(e.message)
    }
  }

  const doInterview = async () => {
    if (!stationId || !slot) {
      message.warning('请选择站点与面试时段')
      return
    }
    try {
      await api.confirmInterview(candidateId, {
        candidate_id: candidateId, station_id: stationId, slot_start: slot,
      })
      message.success('面试已确认')
      setInterviewModal(false)
      load()
      onChanged && onChanged()
    } catch (e) {
      message.error(e.message)
    }
  }

  const revealPhone = async () => {
    if (!phoneReason.trim()) {
      message.warning('查看完整手机号必须填写理由')
      return
    }
    try {
      const r = await api.detokenize({ token: detail.phone_token, reason: phoneReason.trim() })
      setFullPhone(r.value)
      setPhoneModal(false)
      setPhoneReason('')
    } catch (e) {
      message.error(e.message)
    }
  }

  const closePhoneView = () => setFullPhone(null) // shown once, not cached

  return (
    <Drawer
      title={detail ? `候选人 ${detail.name_masked || ''} · ${detail.phone_masked || ''}` : '候选人详情'}
      width={720}
      open={open}
      onClose={onClose}
      loading={loading}
    >
      {detail && (
        <Space direction="vertical" style={{ width: '100%' }} size="middle">
          <Space>
            <Tag color={STATUS_COLOR[detail.status]}>{STATUS_LABEL[detail.status]}</Tag>
            <Text type="secondary">来源：{detail.source_channel}</Text>
            <Text type="secondary">意向度：{detail.intent_score ?? '—'}</Text>
            {detail.reject_reason && <Text type="danger">不合适原因：{detail.reject_reason}</Text>}
          </Space>

          <Card size="small" title="查看完整手机号">
            <Space>
              <Button onClick={() => setPhoneModal(true)}>查看完整号码</Button>
              <Text type="secondary">须填写理由并经保险箱调用；只显示一次，不缓存。</Text>
            </Space>
          </Card>

          <Card size="small" title="AI 建档（可改，修改留痕）">
            <Form form={form} layout="vertical" onFinish={saveProfile}>
              <Form.Item label="出生年月" name="birth_ym"><Input placeholder="YYYY-MM" /></Form.Item>
              <Form.Item label="区域（到街道）" name="area_text"><Input /></Form.Item>
              <Form.Item label="工作类型" name="job_type">
                <Select allowClear options={[
                  { value: 'fulltime', label: '全职' },
                  { value: 'parttime', label: '兼职' },
                  { value: 'undecided', label: '未定' },
                ]} />
              </Form.Item>
              <Form.Item label="有电动车" name="has_ebike" valuePropName="checked"><Switch /></Form.Item>
              <Form.Item label="到岗时间" name="start_text"><Input /></Form.Item>
              <Form.Item label="经验" name="experience_text"><Input.TextArea rows={2} /></Form.Item>
              <Form.Item label="健康证" name="health_cert">
                <Select allowClear options={[
                  { value: 'none', label: '无' }, { value: 'holding', label: '持有' },
                  { value: 'processing', label: '办理中' }, { value: 'unknown', label: '未知' },
                ]} />
              </Form.Item>
              <Form.Item label="意向站点" name="station_id">
                <Select allowClear options={stations.map((s) => ({ value: s.id, label: s.name }))} />
              </Form.Item>
              <Form.Item label="意向度（0–100）" name="intent_score"><Input type="number" min={0} max={100} /></Form.Item>
              <Form.Item>
                <Button type="primary" htmlType="submit">保存建档修改</Button>
              </Form.Item>
            </Form>
            <Divider orientation="left">修改留痕</Divider>
            {detail.audits && detail.audits.length > 0 ? (
              <Timeline
                items={detail.audits.map((a) => ({
                  children: (
                    <span>
                      <b>{a.field}</b>：{a.old_value ?? '（空）'} → {a.new_value ?? '（空）'}
                      <Text type="secondary">（{a.changed_by}，{a.created_at}）</Text>
                    </span>
                  ),
                }))}
              />
            ) : (
              <Text type="secondary">暂无修改记录</Text>
            )}
          </Card>

          <Card size="small" title="资格初筛建议">
            <Descriptions column={1} size="small" bordered>
              {detail.screening.map((s) => (
                <Descriptions.Item key={s.key} label={s.label}>
                  {s.ok ? '✓ ' : '! '}{s.note}
                </Descriptions.Item>
              ))}
            </Descriptions>
          </Card>

          <Card size="small" title="对话摘要（任务 1 mock）">
            <Paragraph>{detail.summary || '暂无摘要'}</Paragraph>
            <Text type="secondary">
              工作类型：{JOB_TYPE_LABEL[detail.job_type] || '—'} · 健康证：
              {HEALTH_LABEL[detail.health_cert] || '—'}
            </Text>
          </Card>

          <Card size="small" title="操作">
            <Space wrap>
              <Button
                type="primary"
                disabled={detail.status !== 'complete'}
                onClick={openInterview}
              >
                确认面试
              </Button>
              <Button disabled={detail.status === 'hired' || detail.status === 'rejected'} onClick={() => setReasonModal('handoff')}>
                转人工跟进
              </Button>
              <Button danger disabled={detail.status === 'rejected'} onClick={() => setReasonModal('reject')}>
                标记不合适
              </Button>
              {detail.status !== 'complete' && (
                <Text type="secondary">确认面试需候选人处于「已完成」状态。</Text>
              )}
            </Space>
          </Card>
        </Space>
      )}

      <Modal
        title={reasonModal === 'reject' ? '标记不合适（必须填写理由）' : '转人工跟进'}
        open={reasonModal !== null}
        onCancel={() => { setReasonModal(null); setReason('') }}
        onOk={() => {
          if (reasonModal === 'reject' && !reason.trim()) {
            message.warning('请填写不合适的理由')
            return
          }
          doStatus(reasonModal === 'reject' ? 'rejected' : 'handoff', reason.trim() || undefined)
        }}
        okText="提交"
        cancelText="取消"
      >
        <Input.TextArea
          rows={3}
          value={reason}
          onChange={(e) => setReason(e.target.value)}
          placeholder={reasonModal === 'reject' ? '请填写不合适的理由（必填）' : '转人工原因（可选）'}
        />
      </Modal>

      <Modal
        title="确认面试"
        open={interviewModal}
        onCancel={() => setInterviewModal(false)}
        onOk={doInterview}
        okText="确认预约"
        cancelText="取消"
      >
        <Space direction="vertical" style={{ width: '100%' }}>
          <Select
            style={{ width: '100%' }}
            value={stationId}
            onChange={setStationId}
            options={stations.map((s) => ({ value: s.id, label: `${s.name}（${s.area}）` }))}
          />
          <Input
            placeholder="面试时段，例如 2026-12-28T09:00:00"
            value={slot}
            onChange={(e) => setSlot(e.target.value)}
          />
          <Alert type="info" showIcon message="预约将按站点名额扣减；名额已满时返回 409，不超卖。" />
        </Space>
      </Modal>

      <Modal
        title="查看完整手机号"
        open={phoneModal}
        onCancel={() => { setPhoneModal(false); setPhoneReason('') }}
        onOk={revealPhone}
        okText="确认查看"
        cancelText="取消"
      >
        <Input.TextArea
          rows={3}
          value={phoneReason}
          onChange={(e) => setPhoneReason(e.target.value)}
          placeholder="请填写查看理由（必填，将写入审计日志）"
        />
      </Modal>

      <Modal
        title="完整手机号（仅显示一次）"
        open={fullPhone !== null}
        onCancel={closePhoneView}
        footer={<Button type="primary" onClick={closePhoneView}>关闭</Button>}
      >
        <Text strong style={{ fontSize: 20 }}>{fullPhone}</Text>
        <Paragraph type="secondary">关闭后不再显示，也不会保存在前端。</Paragraph>
      </Modal>
    </Drawer>
  )
}
