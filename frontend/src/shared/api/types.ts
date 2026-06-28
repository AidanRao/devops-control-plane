export interface ItemsResponse<T> {
  items: T[]
}

export interface PageResponse<T> {
  items: T[]
  total: number
  page: number
  page_size: number
}

export interface CreatedTask {
  id: string
}
