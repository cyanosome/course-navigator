/**
 * Auto-generated from Backend FastAPI OpenAPI schema (`PROD_ROUTERS`).
 * Do not edit manually. Run `uv run python scripts/export_openapi.py` in `backend/`.
 */

export const OPENAPI_PATHS = [
  "/api/assist/ask",
  "/api/courses",
  "/api/courses/{code}/graph",
  "/api/courses/{syllabus_id}",
  "/api/departments",
  "/api/departments/{dept_id}",
  "/api/departments/{dept_id}/graph",
  "/api/departments/{dept_id}/requirements",
  "/api/diagnose/config",
  "/api/diagnose/plan",
  "/api/navi/departments/{department_id}",
  "/api/research/blocks/{block}/end",
  "/api/research/blocks/{block}/start",
  "/api/research/consent",
  "/api/research/events",
  "/api/research/sessions",
  "/api/research/sessions/current",
  "/api/research/sessions/current/end",
  "/api/research/variants/default",
  "/api/research/variants/{variant_id}",
  "/api/search/courses",
  "/assist/ask",
  "/courses",
  "/courses/{code}/graph",
  "/courses/{syllabus_id}",
  "/departments",
  "/departments/{dept_id}",
  "/departments/{dept_id}/graph",
  "/departments/{dept_id}/requirements",
  "/diagnose/config",
  "/diagnose/plan",
  "/navi/departments/{department_id}",
  "/research/blocks/{block}/end",
  "/research/blocks/{block}/start",
  "/research/consent",
  "/research/events",
  "/research/sessions",
  "/research/sessions/current",
  "/research/sessions/current/end",
  "/research/variants/default",
  "/research/variants/{variant_id}",
  "/search/courses",
] as const

export type OpenApiPath = (typeof OPENAPI_PATHS)[number]

export type AssistIn = {
  question: string
  raw_input?: string | null
  client_event_id?: string | null
  options?: AssistOptions | null
  plan_context?: PlanContext | null
}

export type AssistOptions = {
  route?: "mcp_grounded" | "static"
  style?: "standard" | "brief" | "detailed"
  verify?: "on" | "off"
  citations?: "cards" | "text"
}

export type AssistOut = {
  route: "mcp" | "static"
  answer: string
  cited_codes?: string[]
  sources?: Source[]
  unverified_codes?: string[]
  notes?: string[]
  tool_calls?: ToolCallRecord[]
  node_sequence?: string[]
  model?: string | null
  latency_ms: number
  request_id: string
  variant_id: string | null
  options_applied: AssistOptions
  options_ignored: boolean
  route_requested: "mcp_grounded" | "static"
  unverified_items: UnverifiedItem[]
  plan_suggestions?: PlanSuggestions | null
}

export interface BlockPlan {
  block: number
  condition_id: string
  task_set_id: string
  task_ids: string[]
}

export interface BlockStartOut {
  plan: BlockPlan
  variant: VariantOut
}

export type BulletinInfo = {
  subject_name_bulletin: string
  requirement_type: "required" | "elective_required" | "elective"
  credits: number
  assigned_year: number | null
  bulletin_code: string | null
  field_category: string | null
}

export interface ConsentIn {
  consent_version: string
  form_serial: string
  agreed: boolean
}

export type CourseDetail = {
  syllabus_id: string
  course_code: string
  name: string
  subtitle: string | null
  group_id: string | null
  year_min: number | null
  year_max: number | null
  year_range: string | null
  term: "春" | "秋" | "通年" | null
  term_raw: string | null
  slots: string[]
  slot_note: string | null
  credits: number | null
  faculties: string[]
  teacher: string | null
  lead: string
  kind: "required" | "elective_required" | "elective" | null
  detail_url: string | null
  academic_year: number
  description: string | null
  objectives: string | null
  schedule: ScheduleItem[]
  work_outside_class: string | null
  grading_policy: string | null
  evaluation_criteria: string | null
  textbooks: string[]
  textbook_notes: string | null
  references: string[]
  notes: string | null
  instructors: Instructor[]
  language: string | null
  teaching_type: string | null
  bulletin: BulletinInfo | null
  source?: string
}

export interface CourseGraphResponse {
  course_code: string
  title: string
  nodes: GraphNode[]
  edges: GraphEdge[]
}

export type CoursePage = {
  total: number
  limit: number
  offset: number
  items: CourseSummary[]
  kinds_status: "available" | "pending"
}

export type CoursePrereqItem = {
  code: string
  title: string
  credits?: number | null
  term?: string | null
  depth?: number
}

export interface CourseSearchRequest {
  query: string
  mode?: SearchMode
  top_k?: number
  max_depth?: number
}

export interface CourseSearchResponse {
  mode: SearchMode
  query: string
  total_hits: number
  execution_time_ms: number
  results: CourseSearchResultItem[]
}

export type CourseSearchResultItem = {
  code: string
  title: string
  credits?: number | null
  term?: string | null
  category?: string | null
  requirement_category?: string | null
  score: number
  prerequisites?: CoursePrereqItem[]
}

export type CourseSummary = {
  syllabus_id: string
  course_code: string
  name: string
  subtitle: string | null
  group_id: string | null
  year_min: number | null
  year_max: number | null
  year_range: string | null
  term: "春" | "秋" | "通年" | null
  term_raw: string | null
  slots: string[]
  slot_note: string | null
  credits: number | null
  faculties: string[]
  teacher: string | null
  lead: string
  kind: "required" | "elective_required" | "elective" | null
  detail_url: string | null
}

export type CreditBucket = {
  key: "general_education" | "general_designated" | "foreign_language" | "foreign_lang_first" | "foreign_lang_second" | "major" | "major_required" | "major_elective_required"
  label: string
  credits: number
}

export type DataStatus = {
  status: "available" | "pending"
  reason?: string | null
}

export type Department = {
  id: string
  university: string
  faculty: string
  name: string
  dataVersion?: string
  syllabusYear?: number
  frames?: Frame[]
  edges?: FrameEdge[]
  courses?: NaviCourse[]
  interests?: Interest[]
  requirements?: Requirements | null
}

export interface DepartmentDataStatus {
  requirements: DataStatus
  kinds: DataStatus
  classified_courses: number
  similar_to_edges: number
  similar_models: string[]
  group_edges: number
}

export type DepartmentGraph = {
  department_id: string
  edge_types: Array<"prerequisite" | "capstone" | "english_track">
  groups: GroupNode[]
  edges: GroupEdge[]
  interests: InterestOut[]
  members: CourseSummary[]
}

export interface DepartmentOverview {
  id: string
  university_code?: string
  university: string
  faculty: string
  name: string
  syllabus_year: number
  data_version: string
  course_count: number
  group_count: number
  data_status: DepartmentDataStatus
}

export interface DepartmentSummary {
  id: string
  university_code?: string
  university: string
  faculty: string
  name: string
  syllabus_year: number
  data_version: string
  course_count: number
  group_count: number
}

export interface DiagnoseConfigOut {
  department_id: string
  version: string
  config: Record<string, unknown>
}

export type DiagnosePlanIn = {
  department_id: string
  config_version: string
  answers: Record<string, string[] | number>
  start?: TermIn | null
  completed?: string[] | null
  registered?: RegisteredTermIn[] | null
}

export type DiagnosePlanOut = {
  config_version: string
  answers_digest: string
  context_digest?: string | null
  terms: PlanTermOut[]
}

export type DroppedSuggestion = {
  action: "add" | "remove"
  syllabus_id: string
  reason: "not_in_db" | "already_in_plan" | "not_in_plan" | "not_candidate" | "locked" | "completed"
}

export interface EventBatchOut {
  accepted: number
  duplicates: number
  last_seq: number
  warnings: string[]
}

export interface Frame {
  id: string
  year: number
  name: string
  plain: string
  common?: boolean
}

export interface FrameEdge {
  from: string
  to: string
}

export type GradNeed = {
  category: "必修" | "選択" | "教養"
  need: number
}

export type GraduationRequirements = {
  requirement_id: string
  academic_year: number
  total_credits: number
  buckets: CreditBucket[]
  thesis: ThesisRule
  rules_notes: string[]
  term_cap?: number | null
}

export type GraphEdge = {
  source: string
  target: string
  type: string
  score?: number | null
}

export type GraphNode = {
  id: string
  code: string
  title: string
  credits?: number | null
  term?: string | null
  node_type?: string
}

export type GroupEdge = {
  source: string
  target: string
  edge_type: "prerequisite" | "capstone" | "english_track"
  is_major: boolean
}

export type GroupNode = {
  group_id: string
  label: string
  name: string
  plain: string | null
  common: boolean
  academic_year: number
  semester: string | null
  member_count: number
}

export interface HTTPValidationError {
  detail?: ValidationError[]
}

export interface Instructor {
  name: string
  is_primary: boolean
}

export interface Interest {
  id: string
  label: string
  targets?: string[]
  extras?: InterestExtra[]
}

export interface InterestExtra {
  code: string
  why: string
  source: string
}

export interface InterestExtraOut {
  syllabus_id: string
  why: string
  source: string
}

export interface InterestOut {
  id: string
  label: string
  targets: string[]
  extras: InterestExtraOut[]
}

export type NaviCourse = {
  code: string
  name: string
  short?: string | null
  frameId?: string | null
  faculty?: string | null
  year?: number
  yearRange?: string | null
  term?: "春" | "秋" | "通年"
  slots?: string[]
  slotNote?: string | null
  credits?: number | null
  kind?: "必修" | "選択" | "他学部" | null
  grad?: "必修" | "選択" | "教養" | null
  teacher?: TeacherKnown | TeacherNotInSyllabus | TeacherNotDelivered
  learn?: string
  summary?: string
  plan?: string[]
  grading?: string | null
  textbook?: string | null
  syllabusUrl?: string | null
}

export type PlanContext = {
  answers_summary?: string
  terms?: PlanTerm[]
  config_version?: string | null
  answers?: Record<string, string[] | number> | null
  start?: TermIn | null
  completed?: string[] | null
  registered?: RegisteredTermIn[] | null
}

export type PlanCourseOut = {
  syllabus_id: string
  name: string
  credits: number
  slots: string[]
  slot_note: string | null
  score: number
  reasons: ReasonOut[]
  status?: "planned" | "registered"
}

export type PlanSuggestion = {
  syllabus_id: string
  title?: string | null
  reason?: string
  status?: "planned" | "registered"
}

export interface PlanSuggestions {
  add?: PlanSuggestion[]
  remove?: PlanSuggestion[]
  dropped?: DroppedSuggestion[]
}

export interface PlanTerm {
  year: number
  term: string
  syllabus_ids?: string[]
}

export type PlanTermOut = {
  year: number
  term: "春" | "秋"
  credits_total: number
  courses: PlanCourseOut[]
}

export interface ReasonOut {
  primitive: string
  text: string
}

export type RegisteredTermIn = {
  year: number
  term: "春" | "秋"
  syllabus_ids: string[]
}

export interface Requirements {
  total: number
  termCap?: number
  needs?: GradNeed[]
}

export type RequirementsOut = {
  department_id: string
  status: "available" | "pending"
  reason: string | null
  requirements: GraduationRequirements | null
  kinds: DataStatus
  kinds_count: Record<string, number>
  source?: string
}

export type ScheduleItem = {
  number: number | null
  topic: string
}

export type SearchMode = "hybrid" | "similarity" | "pure_graph"

export type SessionOut = {
  session_id: string
  pid: string
  study_id: string
  sequence_id: string
  mode: "onsite" | "remote"
  department_id: string
  consent_version: string
  consent_recorded: boolean
  blocks: BlockPlan[]
  current_block: number | null
  variant: VariantOut | null
  backend_version: string
  completed_blocks: number[]
  last_seq: number
}

export interface SessionStartIn {
  token: string
}

export type Source = {
  code: string
  title: string
  instructor?: string | null
  schedule?: string | null
  credits?: number | null
  excerpt?: string
  origin: string
  url?: string | null
}

export interface TeacherKnown {
  status?: "known"
  name: string
}

export interface TeacherNotDelivered {
  status?: "notDelivered"
}

export interface TeacherNotInSyllabus {
  status?: "notInSyllabus"
}

export type TermIn = {
  year: number
  term: "春" | "秋"
}

export type ThesisRule = {
  max_unearned_required_courses: number
  max_unearned_required_credits: number
  min_major_elective_required_credits: number
  mandatory_courses_completed: string[]
  prerequisite_course: string | null
  raw_condition_text: string
}

export type ToolCallRecord = {
  name: string
  args?: Record<string, unknown>
  result_summary?: string | null
}

export type UnverifiedItem = {
  code: string
  reason: "not_in_db" | "lookup_failed"
}

export type ValidationError = {
  loc: Array<string | number>
  msg: string
  type: string
  input?: unknown
  ctx?: Record<string, unknown>
}

export type VariantFlags = {
  search: "kw" | "kw_filter" | "off"
  graph: "on" | "off"
  recommend: "reach" | "reach_seeded" | "catalog" | "off"
  assistant: "on" | "off"
  ai_route: "mcp_grounded" | "mcp_free" | "static" | "static_llm" | null
  verify: "on" | "off" | null
  citations: "cards" | "text" | null
  first_suggestion: "rule" | "llm" | "none"
  style: "standard" | "brief" | "detailed" | null
  timetable: "on" | "off"
  detail: "full" | "core"
  question_frame: "composed" | "raw" | "composed_guardrail" | null
  toolset: "reused" | "per_request" | null
  rule_edges: "official_all" | "official_prereq" | "with_inferred"
  ai_edges: "official" | "with_similar" | "with_inferred" | null
  model: "default" | "alt" | null
  retrieval: "agent_tools" | "vector_seed" | null
  similar_panel: "off" | "on"
  requirements: "shown" | "hidden"
  diagnose: "off" | "quiz"
}

export type VariantOut = {
  variant_id: string
  condition_id: string | null
  flags: VariantFlags
  flags_version: string
}
