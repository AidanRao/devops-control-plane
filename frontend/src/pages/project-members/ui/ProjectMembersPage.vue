<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowLeft, Search } from 'lucide-vue-next'
import {
  ElAvatar,
  ElEmpty,
  ElOption,
} from 'element-plus'
import {
  addProjectMember,
  fetchProject,
  fetchProjectMembers,
  hasProjectPermission,
  removeProjectMember,
  searchProjectMemberCandidates,
  transferProjectOwnership,
  updateProjectMemberRole,
  type Project,
  type ProjectMember,
  type ProjectRole,
  type UserSummary,
} from '@/entities/project'
import { confirm, notify } from '@/shared/lib/uiFeedback'
import { formatDateTime } from '@/shared/lib/time'
import {
  UiButton,
  UiInput,
  UiMenu,
  UiMenuItem,
  UiResourceList,
  UiSelect,
  UiSettingsSection,
  UiSkeleton,
} from '@/shared/ui'

const props = defineProps<{ projectId: string }>()
const router = useRouter()
const project = ref<Project | null>(null)
const members = ref<ProjectMember[]>([])
const candidates = ref<UserSummary[]>([])
const selectedUserId = ref('')
const selectedRole = ref<'DEVELOPER' | 'REPORTER'>('REPORTER')
const filter = ref('')
const roleFilter = ref<ProjectRole | ''>('')
const memberSort = ref<'newest' | 'oldest'>('newest')
const loading = ref(false)
const loaded = ref(false)
const saving = ref(false)
const candidateLoading = ref(false)
const initialLoading = computed(() => !loaded.value)

const canManage = computed(() => hasProjectPermission(project.value, 'project.members.manage'))
const filteredMembers = computed(() => {
  const query = filter.value.trim().toLowerCase()
  return members.value.filter((member) => {
    if (roleFilter.value && member.role !== roleFilter.value) return false
    if (!query) return true
    return [
      member.user.username,
      member.user.email,
      member.user.sso_user_id,
    ].some((value) => value?.toLowerCase().includes(query))
  }).sort((left, right) => {
    const delta = Date.parse(right.created_at) - Date.parse(left.created_at)
    return memberSort.value === 'newest' ? delta : -delta
  })
})

function displayName(user: UserSummary) {
  return user.username || user.email || user.sso_user_id
}

async function load() {
  loading.value = true
  try {
    const [projectData, memberData] = await Promise.all([
      fetchProject(props.projectId),
      fetchProjectMembers(props.projectId),
    ])
    project.value = projectData
    members.value = memberData
  } catch (error: any) {
    notify.error(error?.response?.data?.detail || '加载项目成员失败')
  } finally {
    loading.value = false
    loaded.value = true
  }
}

async function searchCandidates(query: string) {
  if (!canManage.value) return
  candidateLoading.value = true
  try {
    candidates.value = await searchProjectMemberCandidates(props.projectId, query)
  } finally {
    candidateLoading.value = false
  }
}

async function addMember() {
  if (!selectedUserId.value) {
    notify.warning('请选择用户')
    return
  }
  saving.value = true
  try {
    await addProjectMember(props.projectId, {
      user_id: selectedUserId.value,
      role: selectedRole.value,
    })
    selectedUserId.value = ''
    candidates.value = []
    await load()
    notify.success('项目成员已添加')
  } catch (error: any) {
    notify.error(error?.response?.data?.detail || '添加项目成员失败')
  } finally {
    saving.value = false
  }
}

async function changeRole(member: ProjectMember, role: 'DEVELOPER' | 'REPORTER') {
  saving.value = true
  try {
    await updateProjectMemberRole(props.projectId, member.user.id, role)
    await load()
    notify.success('成员角色已更新')
  } catch (error: any) {
    notify.error(error?.response?.data?.detail || '更新成员角色失败')
  } finally {
    saving.value = false
  }
}

async function removeMember(member: ProjectMember) {
  const accepted = await confirm({
    title: `移除“${displayName(member.user)}”？`,
    description: '移除后，该用户将无法继续访问此项目。',
    confirmText: '移除成员',
    tone: 'danger',
  })
  if (!accepted) return
  saving.value = true
  try {
    await removeProjectMember(props.projectId, member.user.id)
    await load()
    notify.success('项目成员已移除')
  } catch (error: any) {
    notify.error(error?.response?.data?.detail || '移除项目成员失败')
  } finally {
    saving.value = false
  }
}

async function transferOwner(member: ProjectMember) {
  const accepted = await confirm({
    title: `将所有权转移给“${displayName(member.user)}”？`,
    description: '转移后，你将自动变为 Developer，只有新 Owner 可以继续管理成员。',
    confirmText: '转移所有权',
    tone: 'danger',
  })
  if (!accepted) return
  saving.value = true
  try {
    members.value = await transferProjectOwnership(props.projectId, member.user.id)
    project.value = await fetchProject(props.projectId)
    notify.success('项目所有权已转移')
  } catch (error: any) {
    notify.error(error?.response?.data?.detail || '转移项目所有权失败')
  } finally {
    saving.value = false
  }
}

onMounted(load)
</script>

<template>
  <div class="members-page" :aria-busy="initialLoading || undefined">
    <header class="page-header">
      <button class="back-button" @click="router.push({ name: 'project-detail', params: { projectId } })">
        <ArrowLeft :size="16" /> 返回项目
      </button>
      <h1>Members</h1>
      <p v-if="!initialLoading">管理 {{ project?.name || '项目' }} 的成员和访问角色</p>
      <UiSkeleton v-else width="280px" />
    </header>

    <div v-if="initialLoading" class="members-skeleton" aria-hidden="true">
      <UiSkeleton variant="rect" height="172px" />
      <div class="members-skeleton__heading"><UiSkeleton width="150px" /><UiSkeleton width="22px" /></div>
      <div class="members-skeleton__toolbar">
        <UiSkeleton variant="rect" height="36px" />
        <UiSkeleton variant="rect" height="36px" />
        <UiSkeleton variant="rect" height="36px" />
      </div>
      <div class="members-skeleton__list">
        <div v-for="row in 5" :key="row" class="members-skeleton__row">
          <UiSkeleton variant="circle" width="40px" height="40px" />
          <div><UiSkeleton width="42%" /><UiSkeleton width="66%" /><UiSkeleton width="54%" /></div>
          <UiSkeleton width="82%" />
          <UiSkeleton variant="rect" width="96px" height="30px" />
          <UiSkeleton variant="circle" width="28px" height="28px" />
        </div>
      </div>
    </div>

    <template v-else>
    <UiSettingsSection
      v-if="canManage"
      class="invite-panel"
      title="Invite Members"
      description="选择已通过 SSO 登录过的系统用户，并为其分配项目角色。"
      :editable="false"
    >
      <div class="invite-form">
        <label class="invite-field"><span>用户</span>
          <UiSelect
            v-model="selectedUserId"
            filterable remote clearable
            placeholder="按用户名、邮箱或 SSO ID 搜索"
            :remote-method="searchCandidates"
            :loading="candidateLoading"
            @visible-change="(visible: boolean) => visible && searchCandidates('')"
          >
            <ElOption v-for="candidate in candidates" :key="candidate.id" :value="candidate.id" :label="displayName(candidate)">
              <div class="candidate"><strong>{{ displayName(candidate) }}</strong><span>{{ candidate.email || candidate.sso_user_id }}</span></div>
            </ElOption>
          </UiSelect>
        </label>
        <label class="invite-field"><span>角色</span>
          <UiSelect v-model="selectedRole">
            <ElOption value="DEVELOPER" label="Developer" />
            <ElOption value="REPORTER" label="Reporter" />
          </UiSelect>
        </label>
      </div>
      <template #footer><span /></template>
      <template #actions>
        <UiButton variant="primary" :loading="saving" :disabled="!selectedUserId" @click="addMember">添加</UiButton>
      </template>
    </UiSettingsSection>

    <section class="members-section">
      <header class="section-heading">
        <div class="section-heading__tab">
          <h2>Team Members</h2>
          <span>{{ members.length }}</span>
        </div>
      </header>

      <div class="member-toolbar">
        <UiInput v-model="filter" :prefix-icon="Search" placeholder="搜索姓名、邮箱或 SSO ID" clearable />
        <UiSelect v-model="roleFilter" clearable placeholder="全部角色">
          <ElOption value="OWNER" label="Owner" />
          <ElOption value="DEVELOPER" label="Developer" />
          <ElOption value="REPORTER" label="Reporter" />
        </UiSelect>
        <UiSelect v-model="memberSort" aria-label="成员加入时间排序">
          <ElOption value="newest" label="最近加入" />
          <ElOption value="oldest" label="最早加入" />
        </UiSelect>
      </div>

      <UiResourceList v-if="filteredMembers.length" class="member-list" label="项目成员列表">
        <article v-for="member in filteredMembers" :key="member.user.id" class="member-row" role="listitem">
          <ElAvatar :src="member.user.avatar_url || undefined">{{ displayName(member.user).slice(0, 1).toUpperCase() }}</ElAvatar>
          <div class="member-identity">
            <strong>{{ displayName(member.user) }}</strong>
            <span>{{ member.user.email || '未提供邮箱' }}</span>
            <small>SSO ID: {{ member.user.sso_user_id }}</small>
          </div>
          <time class="member-joined" :datetime="member.created_at">{{ formatDateTime(member.created_at) }}</time>
          <div class="member-role">
            <span v-if="member.role === 'OWNER'" class="member-role-label is-owner">Owner</span>
            <UiSelect
              v-else-if="canManage"
              class="member-role-select"
              :model-value="member.role"
              :disabled="saving"
              @change="(role: 'DEVELOPER' | 'REPORTER') => changeRole(member, role)"
            >
              <ElOption value="DEVELOPER" label="Developer" />
              <ElOption value="REPORTER" label="Reporter" />
            </UiSelect>
            <span v-else class="member-role-label">{{ member.role }}</span>
          </div>
          <UiMenu v-if="canManage && member.role !== 'OWNER'" :trigger-label="`${displayName(member.user)} 更多操作`">
            <UiMenuItem :disabled="saving" @select="transferOwner(member)">转移所有权</UiMenuItem>
            <UiMenuItem danger :disabled="saving" @select="removeMember(member)">移除成员</UiMenuItem>
          </UiMenu>
          <span v-else class="member-action-placeholder" />
        </article>
      </UiResourceList>
      <div v-else class="member-empty"><ElEmpty description="没有匹配的成员" :image-size="64" /></div>
    </section>
    </template>
  </div>
</template>

<style scoped>
.members-page {
  box-sizing: border-box;
  width: min(1180px, 100%);
  min-height: 100%;
  margin: 0 auto;
  padding: 32px;
  color: var(--ui-text);
}

.page-header { margin-bottom: 28px; }
.page-header h1 { margin: 18px 0 8px; font-size: 32px; line-height: 1.2; letter-spacing: -.03em; }
.page-header p { margin: 0; font-size: 15px; color: var(--ui-text-secondary); }
.back-button { display: inline-flex; align-items: center; gap: 7px; padding: 0; color: var(--ui-text-secondary); font: inherit; font-size: 13px; cursor: pointer; background: none; border: 0; }
.back-button:hover { color: var(--ui-text); }

.invite-panel { margin-bottom: 38px; }
.members-skeleton { display: grid; gap: 22px; }
.members-skeleton__heading { display: flex; gap: 8px; align-items: center; padding-bottom: 14px; border-bottom: 1px solid var(--ui-border); }
.members-skeleton__toolbar { display: grid; grid-template-columns: minmax(260px, 1fr) 210px 180px; gap: 10px; }
.members-skeleton__list { overflow: hidden; border: 1px solid var(--ui-border); border-radius: var(--ui-radius-md); }
.members-skeleton__row { display: grid; grid-template-columns: 40px minmax(220px, 1fr) 150px 160px 32px; gap: 14px; align-items: center; min-height: 72px; padding: 12px 16px; box-sizing: border-box; border-bottom: 1px solid var(--ui-border); }
.members-skeleton__row:last-child { border-bottom: 0; }
.members-skeleton__row > div { display: grid; gap: 5px; }
.invite-form { display: grid; grid-template-columns: minmax(260px, 1fr) minmax(180px, .52fr); gap: 12px; }
.invite-field { display: flex; min-width: 0; flex-direction: column; gap: 8px; }
.invite-field > span { font-size: 13px; font-weight: 500; color: #3f3f46; }
.candidate { display: flex; min-width: 0; flex-direction: column; gap: 2px; }
.candidate strong, .candidate span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.candidate span { font-size: 12px; color: var(--ui-text-secondary); }

.members-section { min-width: 0; }
.section-heading { margin-bottom: 16px; border-bottom: 1px solid var(--ui-border); }
.section-heading__tab { position: relative; display: inline-flex; align-items: center; gap: 8px; padding: 0 3px 14px; }
.section-heading__tab::after { position: absolute; right: 0; bottom: -1px; left: 0; height: 2px; background: var(--ui-text); content: ''; }
.section-heading h2 { margin: 0; font-size: 16px; font-weight: 600; }
.section-heading span { display: inline-flex; min-width: 20px; height: 20px; align-items: center; justify-content: center; padding: 0 6px; box-sizing: border-box; font-size: 11px; font-weight: 600; color: var(--ui-text-secondary); background: var(--ui-bg-active); border-radius: 999px; }
.member-toolbar { display: grid; grid-template-columns: minmax(260px, 1fr) 210px 180px; gap: 10px; margin-bottom: 14px; }

.member-row { display: grid; grid-template-columns: 40px minmax(220px, 1fr) 150px 160px 32px; gap: 14px; align-items: center; min-height: 72px; padding: 12px 16px; box-sizing: border-box; background: var(--ui-bg); transition: background-color var(--ui-duration-fast) var(--ui-ease); }
.member-row:hover { background: var(--ui-bg-subtle); }
.member-identity { display: flex; min-width: 0; flex-direction: column; gap: 3px; }
.member-identity strong, .member-identity span, .member-identity small { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.member-identity strong { font-size: 14px; font-weight: 600; }
.member-identity span { font-size: 13px; color: #52525b; }
.member-identity small, .member-joined { font-size: 12px; color: var(--ui-text-tertiary); }
.member-role { min-width: 0; }
.member-role-label { display: inline-flex; align-items: center; min-height: 30px; padding: 0 10px; box-sizing: border-box; font-size: 12px; font-weight: 600; color: #52525b; background: var(--ui-bg-active); border-radius: 999px; }
.member-role-label.is-owner { color: var(--ui-warning); background: #fff7ed; border: 1px solid #fed7aa; }
.member-role-select :deep(.el-select__wrapper) { min-height: var(--ui-control-md); }
.member-action-placeholder { width: 32px; height: 32px; }
.member-empty { overflow: hidden; background: var(--ui-bg); border: 1px dashed var(--ui-border-hover); border-radius: var(--ui-radius-md); }

@media (max-width: 900px) {
  .members-page { padding: 24px; }
  .member-toolbar { grid-template-columns: 1fr 1fr; }
  .member-toolbar > :first-child { grid-column: 1 / -1; }
  .member-row { grid-template-columns: 40px minmax(0, 1fr) 150px 32px; }
  .members-skeleton__toolbar { grid-template-columns: 1fr 1fr; }
  .members-skeleton__toolbar > :first-child { grid-column: 1 / -1; }
  .members-skeleton__row { grid-template-columns: 40px minmax(0, 1fr) 150px 32px; }
  .members-skeleton__row > :nth-child(3) { display: none; }
  .member-joined { display: none; }
}

@media (max-width: 640px) {
  .members-page { padding: 20px 16px; }
  .page-header h1 { font-size: 28px; }
  .invite-form, .member-toolbar { grid-template-columns: 1fr; }
  .member-toolbar > :first-child { grid-column: auto; }
  .member-row { grid-template-columns: 36px minmax(0, 1fr) 32px; gap: 11px; padding: 12px; }
  .member-role { grid-column: 2; }
  .member-row > :deep(.ui-menu-trigger), .member-action-placeholder { grid-column: 3; grid-row: 1; }
}
</style>
