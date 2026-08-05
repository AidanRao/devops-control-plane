export function shortCommitSha(commitSha: string): string {
  return commitSha.trim().slice(0, 7)
}

export function githubRepositoryUrl(repositoryFullName: string): string {
  const segments = repositoryFullName
    .trim()
    .split('/')
    .map(segment => segment.trim())
    .filter(Boolean)

  if (segments.length !== 2) return ''
  return `https://github.com/${segments.map(encodeURIComponent).join('/')}`
}

export function githubCommitUrl(
  repositoryFullName: string,
  commitSha: string,
): string {
  const repositoryUrl = githubRepositoryUrl(repositoryFullName)
  const commit = commitSha.trim()
  if (!repositoryUrl || !commit) return ''
  return `${repositoryUrl}/commit/${encodeURIComponent(commit)}`
}

export function githubBranchUrl(
  repositoryFullName: string,
  branch: string,
): string {
  const repositoryUrl = githubRepositoryUrl(repositoryFullName)
  const branchPath = branch
    .trim()
    .split('/')
    .map(encodeURIComponent)
    .join('/')

  if (!repositoryUrl || !branchPath) return ''
  return `${repositoryUrl}/tree/${branchPath}`
}
