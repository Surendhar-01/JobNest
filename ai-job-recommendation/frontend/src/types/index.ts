export interface Job { id:string; title:string|null; company:string|null; location:string|null; description:string|null; skills:string[]|null; experience:string|null; salary:string|null; job_type:string|null; employment_type?:string|null; posted_date:string|null; application_url:string|null; source:string; collected_at:string; qualification?:string|null; department?:string|null; work_mode?:string|null; experience_min?:number|null; salary_min?:number|null; salary_max?:number|null; is_demo:boolean; is_active:boolean; similar_jobs?:Job[] }
export interface Page<T> {items:T[];total:number;page:number;page_size:number;data_mode?:string}
export interface Profile {id:string;full_name:string;email:string;role:'student'|'admin';phone:string|null;photo_url:string|null;department:string|null;degree:string|null;college:string|null;graduation_year:number|null;current_location:string|null;preferred_location:string|null;preferred_job_type:string|null;expected_salary:number|null;technical_skills:string[];soft_skills:string[];certifications:string[];projects:string[];internship_experience:string|null;work_experience:string|null;experience_years:number|null;created_at?:string;is_active?:boolean}
export interface ResumeAnalysis {
  name?: string | null;
  full_name?: string;
  college?: string;
  degree?: string;
  current_year?: string;
  department?: string;
  graduation_year?: string;
  cgpa?: string;
  email?: string;
  phone?: string;
  location?: string;
  linkedin_url?: string;
  github_url?: string;
  portfolio_url?: string;
  technical_skills?: string[];
  programming_languages?: string[];
  frameworks?: string[];
  tools_and_technologies?: string[];
  soft_skills?: string[];
  skills?: string[];
  educational_qualifications?: string[];
  education?: string[];
  work_experience?: string[];
  internships?: string[];
  experience?: string[];
  projects?: string[];
  certifications?: string[];
  achievements?: string[];
  career_interests?: string[];
  professional_summary?: string;
  summary?: string;
  suggested_roles?: string[];
  provenance?: string;
}
export interface Resume {id:string;file_name:string;size_bytes:number;status:'uploaded'|'analyzing'|'analyzed'|'failed';analysis:ResumeAnalysis|null;reviewed:boolean;error:string|null;created_at:string}
export interface Explanation {matching_skills:string[];missing_skills:string[];eligibility:string;reason:string;components:Record<string,number>;breakdown_percentages?:Record<string,number|null>;weights:Record<string,number>;skill_basis:string;disclaimer:string}
export interface Recommendation {id?:string;job_id:string;score:number;explanation:Explanation;job:Job|null;ai_explanation?:string}
export interface Saved {id:string;job_id:string;created_at:string;job:Job|null}
export type ApplicationStatus='Saved'|'Applied'|'Interview'|'Offer'|'Selected'|'Rejected'
export interface Application {id:string;job_id:string;status:ApplicationStatus;notes:string;history:{status:string;at:string}[];updated_at:string;job:Job|null}
export interface ChatConversation {id:string;user_id:string;title:string;created_at:string;updated_at:string}
export interface ChatMessage {id:string;conversation_id:string;user_id:string;role:'user'|'assistant';message:string;metadata?:{jobs?:Partial<Job>[];sources?:{title:string;url:string}[]};created_at:string}
export interface SkillRoadmapStep {skill:string;priority:'High'|'Medium'|'Low';why_important:string;recommended_order:number;resources:string[]}
export interface SkillGapAnalysis {id:string;user_id:string;job_id:string|null;target_role:string;existing_skills:string[];matching_skills:string[];missing_skills:string[];learning_roadmap:SkillRoadmapStep[];explanation:string;created_at:string}
export interface ResumeImprovement {resume_id:string;file_name?:string;target_role:string;strengths:string[];missing_information:string[];weak_descriptions:string[];skill_improvements:string[];project_suggestions:string[];summary_improvements:string;recommended_keywords:string[];quality_feedback:string}
export interface Health {status:string;supabase_configured:boolean;practice_preview:boolean;service_key_configured:boolean;semantic_model:string}
export interface Stats {total:number;practice_jobs:number;sources:Record<string,number>;departments:Record<string,number>}
export interface Dashboard {profile:Profile;matching_jobs:number;saved_jobs:number;applications:number;profile_completion:number;resume:Resume|null;application_statuses:Record<string,number>;recommendations:Recommendation[];recent_jobs:Job[];department_jobs:Job[]}
export interface Source {id:string;name:string;url:string;permission_url:string;adapter:'practice'|'json_api';enabled:boolean;permitted:boolean;interval_seconds:number;configuration_status:string;access_denied:boolean;last_attempt:string|null;last_success:string|null;latest_status?:string|null;latest_error?:string|null}
export interface ScrapeLog {id:string;source_id:string;status:string;job_count:number;inserted_count?:number;updated_count?:number;error:string|null;started_at:string;finished_at:string|null}
export interface AdminStats {users:number;jobs:number;active_jobs:number;active_sources:number;jobs_collected_latest_run:number;latest_successful_refresh:string|null;scheduled_refresh:{enabled:boolean;interval_seconds:number}|null;jobs_by_source:Record<string,number>;jobs_by_department:Record<string,number>;jobs_by_location:Record<string,number>;job_types:Record<string,number>;frequently_requested_skills:Record<string,number>;user_growth:Record<string,number>;collection_trends:{date:string;runs:number;jobs:number}[];resume_statuses:Record<string,number>;collection_statuses:Record<string,number>;recent_logs:ScrapeLog[];recent_errors:ScrapeLog[];activity:{id:string;action:string;created_at:string}[]}
export interface AdminUser {id:string;full_name:string;email:string;role:'student'|'admin';department:string|null;created_at:string;is_active:boolean}
