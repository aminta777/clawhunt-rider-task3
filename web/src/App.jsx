import { Layout, Tabs, Typography, message } from 'antd'
import CandidateList from './components/CandidateList'
import ScheduleView from './components/ScheduleView'
import StationManager from './components/StationManager'
import Watermark from './components/Watermark'
import { API_BASE_URL } from './api'

const { Header, Content } = Layout
const { Title, Text } = Typography

export default function App() {
  return (
    <Layout style={{ minHeight: '100vh', background: '#f5f5f5' }}>
      <Header style={{ background: '#001529', padding: '0 24px', height: 'auto', lineHeight: 'normal' }}>
        <div style={{ padding: '16px 0' }}>
          <Title level={3} style={{ color: '#fff', margin: 0 }}>
            招聘工作台（任务 3/5 MVP）
          </Title>
          <Text style={{ color: 'rgba(255,255,255,0.65)' }}>
            骑手招聘 · 候选人 / 线索 / 站点 / 预约 / 面试日程 · 数据为合成数据，不含任何个人信息 · 后端：
            {API_BASE_URL}
          </Text>
        </div>
      </Header>
      <Content style={{ padding: 24, maxWidth: 1200, margin: '0 auto', width: '100%' }}>
        <Tabs
          defaultActiveKey="candidates"
          items={[
            { key: 'candidates', label: '我的候选人', children: <CandidateList /> },
            { key: 'schedule', label: '面试日程', children: <ScheduleView /> },
            { key: 'stations', label: '站点与名额', children: <StationManager /> },
          ]}
        />
      </Content>
      <Watermark />
    </Layout>
  )
}
