<script setup lang="ts">
import { GitCommitHorizontal } from 'lucide-vue-next'
import type { GitHubMetadata } from '@/entities/delivery'
import { UiPopover } from '@/shared/ui'

const props = defineProps<{
  metadata: GitHubMetadata
}>()

function initials(value: string) {
  return (value || '?').slice(0, 2).toUpperCase()
}

function commitAuthorName() {
  const author = props.metadata.commit_author
  return author.name || author.username || author.email || 'Unknown author'
}

function commitAuthorSecondary() {
  const author = props.metadata.commit_author
  if (!author.email || author.email === commitAuthorName()) return ''
  return author.email
}
</script>

<template>
  <UiPopover
    content-class="delivery-author-popover"
    side="bottom"
    align="end"
    :side-offset="8"
    :collision-padding="12"
  >
    <template #trigger>
      <button
        type="button"
        class="delivery-author-trigger"
        :aria-label="`View GitHub user and commit author for ${metadata.github_user.login || 'this deployment'}`"
        @click.stop
        @keydown.stop
      >
        <span class="delivery-author-avatar">
          <span class="delivery-author-avatar__fallback">
            {{ initials(metadata.github_user.login) }}
          </span>
          <img
            v-if="metadata.github_user.avatar_url"
            :src="metadata.github_user.avatar_url"
            :alt="`${metadata.github_user.login || 'GitHub user'} avatar`"
            @error="($event.currentTarget as HTMLImageElement).remove()"
          >
        </span>
      </button>
    </template>

    <div class="delivery-author-popover__item">
      <span class="delivery-author-popover__icon">
        <GitCommitHorizontal :size="18" />
      </span>
      <div>
        <span class="delivery-author-popover__label">Commit Author</span>
        <strong :title="commitAuthorName()">{{ commitAuthorName() }}</strong>
        <small
          v-if="commitAuthorSecondary()"
          :title="commitAuthorSecondary()"
        >
          {{ commitAuthorSecondary() }}
        </small>
      </div>
    </div>

    <div class="delivery-author-popover__item">
      <span class="delivery-author-avatar">
        <span class="delivery-author-avatar__fallback">
          {{ initials(metadata.github_user.login) }}
        </span>
        <img
          v-if="metadata.github_user.avatar_url"
          :src="metadata.github_user.avatar_url"
          :alt="`${metadata.github_user.login || 'GitHub user'} avatar`"
          @error="($event.currentTarget as HTMLImageElement).remove()"
        >
      </span>
      <div>
        <span class="delivery-author-popover__label">GitHub User</span>
        <a
          v-if="metadata.github_user.profile_url"
          :href="metadata.github_user.profile_url"
          target="_blank"
          rel="noopener noreferrer"
        >
          {{ metadata.github_user.login || 'GitHub' }}
        </a>
        <strong v-else>{{ metadata.github_user.login || 'GitHub' }}</strong>
      </div>
    </div>
  </UiPopover>
</template>

<style scoped>
.delivery-author-trigger {
  width: 28px;
  height: 28px;
  display: inline-flex;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  padding: 0;
  border: 0;
  border-radius: 999px;
  background: transparent;
  cursor: pointer;
}

.delivery-author-trigger:hover {
  box-shadow: 0 0 0 3px rgb(37 99 235 / 10%);
}

.delivery-author-trigger:focus-visible {
  outline: 2px solid #2563eb;
  outline-offset: 2px;
}

.delivery-author-avatar,
.delivery-author-avatar img,
.delivery-author-avatar__fallback {
  width: 26px;
  height: 26px;
  box-sizing: border-box;
  border-radius: 999px;
}

.delivery-author-avatar {
  position: relative;
  display: inline-flex;
  flex: 0 0 auto;
  overflow: hidden;
  border: 1px solid #e4e4e7;
}

.delivery-author-avatar img {
  position: absolute;
  inset: 0;
  object-fit: cover;
}

.delivery-author-avatar__fallback {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  background: #f4f4f5;
  color: #52525b;
  font-size: 10px;
  font-weight: 700;
}
</style>

<style>
.delivery-author-popover {
  width: min(300px, calc(100vw - 24px));
  display: grid;
  gap: 16px;
  padding: 16px;
}

.delivery-author-popover__item {
  min-width: 0;
  display: grid;
  grid-template-columns: 28px minmax(0, 1fr);
  align-items: center;
  gap: 11px;
}

.delivery-author-popover__item > div {
  min-width: 0;
  display: grid;
  gap: 2px;
}

.delivery-author-popover__icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  color: #52525b;
}

.delivery-author-popover__label {
  color: #71717a;
  font-size: 12px;
}

.delivery-author-popover strong,
.delivery-author-popover a,
.delivery-author-popover small {
  overflow: hidden;
  color: #27272a;
  line-height: 1.35;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.delivery-author-popover strong,
.delivery-author-popover a {
  font-size: 14px;
  font-weight: 500;
}

.delivery-author-popover a {
  width: fit-content;
  max-width: 100%;
  color: #2563eb;
  text-decoration: none;
}

.delivery-author-popover a:hover {
  text-decoration: underline;
  text-underline-offset: 3px;
}

.delivery-author-popover small {
  font-size: 12px;
}

</style>
