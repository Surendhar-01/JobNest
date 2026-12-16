import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import {
  Alert,
  Button,
  Card,
  Col,
  Empty as AntEmpty,
  Input,
  Modal,
  Pagination,
  Row,
  Select,
  Skeleton as AntSkeleton,
  Space,
  Spin,
  Tag,
  Typography,
} from 'antd'
import {
  BankOutlined,
  BookFilled,
  BookOutlined,
  BulbOutlined,
  CheckCircleFilled,
  DollarOutlined,
  EnvironmentOutlined,
  ExperimentOutlined,
  ExportOutlined,
  InfoCircleOutlined,
  PlusCircleFilled,
  ReloadOutlined,
  SearchOutlined,
  ThunderboltFilled,
} from '@ant-design/icons'
import { api, errorMessage, get, LONG_REQUEST_TIMEOUT_MS } from '../services/api'
import { safeApplicationUrl } from '../components/JobCard'
import { ErrorState } from '../components/UI'
import type { Page, Recommendation } from '../types'

const { Title, Text, Paragraph } = Typography

export function Recommendations() {
  const cache = useQueryClient()
  const [page, setPage] = useState(1)
  const [titleFilter, setTitleFilter] = useState('')
  const [companyFilter, setCompanyFilter] = useState('')
  const [locationFilter, setLocationFilter] = useState('')
  const [skillFilter, setSkillFilter] = useState('')
  const [experienceFilter, setExperienceFilter] = useState<string>('')
  const [salaryFilter, setSalaryFilter] = useState<string>('')
  const [sortBy, setSortBy] = useState<'score' | 'date' | 'salary'>('score')
  const [explainModal, setExplainModal] = useState<{
    open: boolean
    title: string
    loading: boolean
    text: string
  }>({ open: false, title: '', loading: false, text: '' })

  const { data, isLoading, isError, error, refetch } = useQuery<Page<Recommendation>>({
    queryKey: ['/recommendations', page],
    queryFn: () => get<Page<Recommendation>>('/recommendations', { page, page_size: 50 }),
  })

  const savedQuery = useQuery<{ items: { job_id: string }[] }>({
    queryKey: ['/saved-jobs', 'ids'],
    queryFn: () => get<{ items: { job_id: string }[] }>('/saved-jobs', { page: 1, page_size: 100 }),
  })

  const savedJobIds = useMemo(
    () => new Set((savedQuery.data?.items || []).map((item) => item.job_id)),
    [savedQuery.data?.items]
  )

  const generateMutation = useMutation({
    mutationFn: async () => {
      const res = await api.post('/recommendations/generate', undefined, { timeout: LONG_REQUEST_TIMEOUT_MS })
      return res.data
    },
    onSuccess: (res) => {
      cache.invalidateQueries({ queryKey: ['/recommendations'] })
      cache.invalidateQueries({ queryKey: ['/users/me/dashboard'] })
      toast.success(`Generated ${res.total} full-time AI job recommendations!`)
    },
    onError: (err) => {
      toast.error(errorMessage(err))
    },
  })

  const saveMutation = useMutation({
    mutationFn: async (jobId: string) => {
      if (savedJobIds.has(jobId)) {
        await api.delete(`/saved-jobs/${jobId}`)
        return false
      }
      await api.post('/saved-jobs', { job_id: jobId })
      return true
    },
    onSuccess: (savedNow) => {
      cache.invalidateQueries({ queryKey: ['/saved-jobs'] })
      cache.invalidateQueries({ queryKey: ['/users/me/dashboard'] })
      toast.success(savedNow ? 'Full-time job saved!' : 'Removed from saved jobs')
    },
    onError: (err) => toast.error(errorMessage(err)),
  })

  async function openAiExplain(jobId: string, title: string) {
    setExplainModal({ open: true, title, loading: true, text: '' })
    try {
      const res = await get<Recommendation>(`/recommendations/${jobId}`, { explain: true })
      setExplainModal({
        open: true,
        title,
        loading: false,
        text: res.ai_explanation || res.explanation?.reason || 'Match explanation unavailable.',
      })
    } catch (err) {
      setExplainModal({
        open: true,
        title,
        loading: false,
        text: errorMessage(err),
      })
    }
  }

  const filteredItems = useMemo(() => {
    const rows = (data?.items || []).filter((rec) => {
      const job = rec.job
      if (!job) return false
      if (titleFilter.trim() && !(job.title || '').toLowerCase().includes(titleFilter.trim().toLowerCase())) {
        return false
      }
      if (companyFilter.trim() && !(job.company || '').toLowerCase().includes(companyFilter.trim().toLowerCase())) {
        return false
      }
      if (locationFilter.trim() && !(job.location || '').toLowerCase().includes(locationFilter.trim().toLowerCase())) {
        return false
      }
      if (skillFilter.trim()) {
        const querySkill = skillFilter.trim().toLowerCase()
        const allSkills = [...(job.skills || []), ...(rec.explanation?.matching_skills || [])].map((s) =>
          s.toLowerCase()
        )
        if (!allSkills.some((s) => s.includes(querySkill))) {
          return false
        }
      }
      if (experienceFilter) {
        const maxExp = parseFloat(experienceFilter)
        if (job.experience_min !== null && job.experience_min !== undefined && job.experience_min > maxExp) {
          return false
        }
      }
      if (salaryFilter === 'disclosed' && !job.salary && !job.salary_min) {
        return false
      }
      return true
    })

    if (sortBy === 'date') {
      return rows.slice().sort((a, b) => (b.job?.posted_date || '').localeCompare(a.job?.posted_date || ''))
    }
    if (sortBy === 'salary') {
      return rows.slice().sort((a, b) => {
        const salA = a.job?.salary_max || a.job?.salary_min || 0
        const salB = b.job?.salary_max || b.job?.salary_min || 0
        return salB - salA
      })
    }
    return rows.slice().sort((a, b) => b.score - a.score)
  }, [data?.items, titleFilter, companyFilter, locationFilter, skillFilter, experienceFilter, salaryFilter, sortBy])

  return (
    <div style={{ maxWidth: 1280, margin: '0 auto', padding: '24px 16px 48px' }}>
      {/* Top Banner */}
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          marginBottom: 24,
          paddingBottom: 16,
          borderBottom: '1px solid #e2e8f0',
          flexWrap: 'wrap',
          gap: 16,
        }}
      >
        <div>
          <Text strong style={{ fontSize: 12, color: '#2563eb', textTransform: 'uppercase', letterSpacing: 1 }}>
            <ThunderboltFilled style={{ marginRight: 6 }} /> AI Matching Engine · Full-Time Jobs Only
          </Text>
          <Title level={2} style={{ margin: '4px 0 0', fontWeight: 800, color: '#0f172a' }}>
            Personalized Job Recommendations
          </Title>
          <Text type="secondary" style={{ fontSize: 13, maxWidth: 700, display: 'block', marginTop: 4 }}>
            Deterministic match percentages combining semantic similarity, skills, qualifications, experience, and location for verified full-time roles.
          </Text>
        </div>

        <Button
          type="primary"
          size="large"
          icon={<ReloadOutlined spin={generateMutation.isPending} />}
          loading={generateMutation.isPending}
          onClick={() => generateMutation.mutate()}
          style={{ borderRadius: 10, fontWeight: 600 }}
        >
          {generateMutation.isPending ? 'Analyzing Listings...' : 'Recalculate Matches'}
        </Button>
      </div>

      {/* Model Disclaimer */}
      <Alert
        message="Transparent Scoring Model & Full-Time Policy"
        description="Weights: 45% semantic relevance, 25% skill overlap, 10% qualification match, 10% experience compatibility, 5% location, and 5% full-time employment type. Only verified full-time jobs are ranked."
        type="info"
        showIcon
        icon={<InfoCircleOutlined />}
        style={{ borderRadius: 14, marginBottom: 20, border: '1px solid #bfdbfe', background: '#eff6ff' }}
      />

      {/* Filter & Sort Controls (Full-time only, no unsupported employment types) */}
      <Card style={{ borderRadius: 16, border: '1px solid #e2e8f0', marginBottom: 24 }}>
        <Row gutter={[12, 12]}>
          <Col xs={24} sm={12} md={6}>
            <Input
              allowClear
              prefix={<SearchOutlined />}
              placeholder="Filter by job title..."
              value={titleFilter}
              onChange={(e) => setTitleFilter(e.target.value)}
            />
          </Col>
          <Col xs={24} sm={12} md={6}>
            <Input
              allowClear
              placeholder="Filter by company..."
              value={companyFilter}
              onChange={(e) => setCompanyFilter(e.target.value)}
            />
          </Col>
          <Col xs={24} sm={12} md={6}>
            <Input
              allowClear
              placeholder="Filter by location..."
              value={locationFilter}
              onChange={(e) => setLocationFilter(e.target.value)}
            />
          </Col>
          <Col xs={24} sm={12} md={6}>
            <Input
              allowClear
              placeholder="Required skill (e.g. Python)..."
              value={skillFilter}
              onChange={(e) => setSkillFilter(e.target.value)}
            />
          </Col>
          <Col xs={24} sm={8} md={6}>
            <Select
              allowClear
              placeholder="Experience level"
              value={experienceFilter || undefined}
              onChange={(val) => setExperienceFilter(val || '')}
              style={{ width: '100%' }}
              options={[
                { label: 'Fresher (0-1 yrs)', value: '1' },
                { label: '≤ 2 years', value: '2' },
                { label: '≤ 5 years', value: '5' },
              ]}
            />
          </Col>
          <Col xs={24} sm={8} md={6}>
            <Select
              allowClear
              placeholder="Salary availability"
              value={salaryFilter || undefined}
              onChange={(val) => setSalaryFilter(val || '')}
              style={{ width: '100%' }}
              options={[{ label: 'Disclosed Salary Only', value: 'disclosed' }]}
            />
          </Col>
          <Col xs={24} sm={8} md={6}>
            <Select
              value={sortBy}
              onChange={(val) => setSortBy(val)}
              style={{ width: '100%' }}
              options={[
                { label: 'Sort: Highest Match', value: 'score' },
                { label: 'Sort: Latest Jobs', value: 'date' },
                { label: 'Sort: Highest Salary', value: 'salary' },
              ]}
            />
          </Col>
        </Row>
      </Card>

      {/* Loading Skeletons */}
      {isLoading && (
        <Row gutter={[16, 16]}>
          {[1, 2, 3].map((i) => (
            <Col xs={24} md={12} lg={8} key={i}>
              <Card style={{ borderRadius: 16, border: '1px solid #e2e8f0' }}>
                <AntSkeleton active paragraph={{ rows: 4 }} />
              </Card>
            </Col>
          ))}
        </Row>
      )}

      {/* Error State */}
      {isError && <ErrorState error={error} retry={() => void refetch()} />}

      {/* Empty State */}
      {!isLoading && !isError && filteredItems.length === 0 && (
        <Card style={{ borderRadius: 16, textAlign: 'center', padding: '40px 0', border: '1px solid #e2e8f0' }}>
          <AntEmpty
            description={
              <div>
                <Text strong style={{ fontSize: 16, display: 'block', color: '#1e293b' }}>
                  {(data?.items || []).length === 0
                    ? 'No recommendations generated yet'
                    : 'No matching full-time jobs for the current filters'}
                </Text>
                <Text type="secondary" style={{ fontSize: 13 }}>
                  {(data?.items || []).length === 0
                    ? "Click 'Recalculate Matches' to analyze your profile and resume against verified full-time listings."
                    : 'Try clearing one or more filters to view more full-time recommendations.'}
                </Text>
              </div>
            }
          >
            <Button
              type="primary"
              size="large"
              onClick={() => generateMutation.mutate()}
              loading={generateMutation.isPending}
              style={{ borderRadius: 8, marginTop: 12 }}
            >
              Run Recommendation Engine Now
            </Button>
          </AntEmpty>
        </Card>
      )}

      {/* Recommendations Cards Grid */}
      {!isLoading && !isError && filteredItems.length > 0 && (
        <>
          <Row gutter={[20, 20]}>
            {filteredItems.map((rec) => {
              const job = rec.job
              if (!job) return null
              const applyUrl = safeApplicationUrl(job.application_url)
              const exp = rec.explanation
              const isSaved = savedJobIds.has(job.id)
              const pcts = exp.breakdown_percentages

              return (
                <Col xs={24} md={12} lg={8} key={rec.id || job.id}>
                  <Card
                    hoverable
                    style={{
                      borderRadius: 16,
                      border: '1px solid #e2e8f0',
                      height: '100%',
                      display: 'flex',
                      flexDirection: 'column',
                    }}
                    styles={{
                      body: {
                        padding: 22,
                        display: 'flex',
                        flexDirection: 'column',
                        justifyContent: 'space-between',
                        flex: 1,
                      },
                    }}
                  >
                    <div>
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 }}>
                        <Text strong style={{ fontSize: 13, color: '#64748b' }}>
                          {job.company || 'Company'}
                        </Text>
                        <Space size={6}>
                          <Tag color="success" style={{ fontWeight: 700, borderRadius: 12, padding: '2px 8px', margin: 0 }}>
                            ✦ {rec.score.toFixed(0)}% Match
                          </Tag>
                          <Button
                            type="text"
                            size="small"
                            icon={isSaved ? <BookFilled style={{ color: '#2563eb' }} /> : <BookOutlined />}
                            onClick={() => saveMutation.mutate(job.id)}
                            title={isSaved ? 'Remove from saved jobs' : 'Save job'}
                          />
                        </Space>
                      </div>

                      <Link
                        to={`/jobs/${job.id}`}
                        style={{
                          fontSize: 17,
                          fontWeight: 700,
                          color: '#0f172a',
                          display: 'block',
                          marginBottom: 8,
                          lineHeight: 1.3,
                          textDecoration: 'none',
                        }}
                      >
                        {job.title}
                      </Link>

                      <Space wrap size={12} style={{ fontSize: 12, color: '#64748b', marginBottom: 12 }}>
                        <span>
                          <EnvironmentOutlined style={{ marginRight: 4 }} />
                          {job.location || 'Remote'}
                        </span>
                        <span>
                          <BankOutlined style={{ marginRight: 4 }} />
                          Full-time
                        </span>
                        {job.salary && (
                          <span>
                            <DollarOutlined style={{ marginRight: 4 }} />
                            {job.salary}
                          </span>
                        )}
                      </Space>

                      {pcts && (
                        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4, marginBottom: 12 }}>
                          <Tag style={{ fontSize: 11, margin: 0 }}>Skills {pcts.skills_match ?? 0}%</Tag>
                          {pcts.education_match !== null && pcts.education_match !== undefined && (
                            <Tag style={{ fontSize: 11, margin: 0 }}>Edu {pcts.education_match}%</Tag>
                          )}
                          {pcts.experience_match !== null && pcts.experience_match !== undefined && (
                            <Tag style={{ fontSize: 11, margin: 0 }}>Exp {pcts.experience_match}%</Tag>
                          )}
                        </div>
                      )}

                      <div style={{ paddingTop: 10, borderTop: '1px solid #f1f5f9', marginBottom: 14 }}>
                        {exp.matching_skills && exp.matching_skills.length > 0 && (
                          <div style={{ marginBottom: 8 }}>
                            <Text strong style={{ fontSize: 11, color: '#475569', display: 'block', marginBottom: 4 }}>
                              Matching Skills:
                            </Text>
                            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4 }}>
                              {exp.matching_skills.slice(0, 4).map((s) => (
                                <Tag key={s} color="cyan" style={{ fontSize: 11, margin: 0 }}>
                                  <CheckCircleFilled /> {s}
                                </Tag>
                              ))}
                            </div>
                          </div>
                        )}

                        {exp.missing_skills && exp.missing_skills.length > 0 && (
                          <div>
                            <Text strong style={{ fontSize: 11, color: '#475569', display: 'block', marginBottom: 4 }}>
                              Missing Skills:
                            </Text>
                            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4 }}>
                              {exp.missing_skills.slice(0, 3).map((s) => (
                                <Tag key={s} color="warning" style={{ fontSize: 11, margin: 0 }}>
                                  <PlusCircleFilled /> {s}
                                </Tag>
                              ))}
                            </div>
                          </div>
                        )}
                      </div>

                      <Paragraph
                        ellipsis={{ rows: 2 }}
                        style={{
                          fontSize: 12,
                          color: '#475569',
                          background: '#f8fafc',
                          padding: 10,
                          borderRadius: 8,
                          border: '1px solid #e2e8f0',
                          marginBottom: 14,
                        }}
                      >
                        {exp.reason}
                      </Paragraph>
                    </div>

                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', paddingTop: 12, borderTop: '1px solid #f1f5f9', flexWrap: 'wrap', gap: 8 }}>
                      <Space size={8}>
                        <Link to={`/jobs/${job.id}`} style={{ fontWeight: 600, fontSize: 12, color: '#2563eb' }}>
                          Details
                        </Link>
                        <Button
                          type="link"
                          size="small"
                          icon={<BulbOutlined />}
                          onClick={() => void openAiExplain(job.id, job.title || 'Job Match')}
                          style={{ padding: 0, fontSize: 12 }}
                        >
                          AI Explain
                        </Button>
                        <Link to={`/skill-gap?job_id=${job.id}`} style={{ fontSize: 12, color: '#4f46e5', fontWeight: 600 }}>
                          <ExperimentOutlined /> Skill Gap
                        </Link>
                      </Space>

                      {applyUrl && (
                        <Button
                          type="link"
                          size="small"
                          icon={<ExportOutlined />}
                          href={applyUrl}
                          target="_blank"
                          rel="noopener noreferrer"
                          style={{ padding: 0, fontWeight: 600 }}
                        >
                          Apply
                        </Button>
                      )}
                    </div>
                  </Card>
                </Col>
              )
            })}
          </Row>

          <div style={{ display: 'flex', justifyContent: 'center', marginTop: 32 }}>
            <Pagination
              current={page}
              total={data?.total || 0}
              pageSize={data?.page_size || 50}
              showSizeChanger={false}
              onChange={(nextPage) => setPage(nextPage)}
            />
          </div>
        </>
      )}

      <Modal
        title={`AI Match Explanation — ${explainModal.title}`}
        open={explainModal.open}
        onCancel={() => setExplainModal((prev) => ({ ...prev, open: false }))}
        footer={[
          <Button key="close" type="primary" onClick={() => setExplainModal((prev) => ({ ...prev, open: false }))}>
            Close
          </Button>,
        ]}
      >
        {explainModal.loading ? (
          <div style={{ textAlign: 'center', padding: '24px 0' }}>
            <Spin tip="Generating Groq career explanation..." />
          </div>
        ) : (
          <Paragraph style={{ whiteSpace: 'pre-wrap', lineHeight: 1.7, margin: 0 }}>
            {explainModal.text}
          </Paragraph>
        )}
      </Modal>
    </div>
  )
}

export default Recommendations
