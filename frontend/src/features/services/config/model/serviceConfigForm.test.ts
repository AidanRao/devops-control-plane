import { describe, expect, it } from 'vitest'
import {
  createServiceConfigForm,
  serviceConfigFormToEnvironmentPayload,
  serviceConfigToForm,
} from './serviceConfigForm'

describe('structured service environment variables', () => {
  it('keeps sensitive and note metadata when loading and saving', () => {
    const form = serviceConfigToForm({
      env: [{
        key: 'API_TOKEN',
        value: 'secret',
        sensitive: true,
        note: '每季度轮换',
      }],
    })
    form.defaultAgentId = 'agent-1'
    form.containerName = 'api'

    expect(form.env[0]).toMatchObject({
      key: 'API_TOKEN',
      value: 'secret',
      sensitive: true,
      note: '每季度轮换',
    })
    expect(serviceConfigFormToEnvironmentPayload(form).env).toEqual([{
      id: null,
      key: 'API_TOKEN',
      value: 'secret',
      sensitive: true,
      note: '每季度轮换',
      created_at: null,
      updated_at: null,
    }])
    expect(serviceConfigFormToEnvironmentPayload(form)).not.toHaveProperty('network_ids')
  })

  it('defaults new variables to non-sensitive and rejects duplicate keys', () => {
    const form = createServiceConfigForm()
    form.defaultAgentId = 'agent-1'
    form.containerName = 'api'
    form.env = [
      { id: 1, variableId: null, key: 'APP_ENV', value: 'prod', sensitive: false, note: '', createdAt: null, updatedAt: null },
      { id: 2, variableId: null, key: 'APP_ENV', value: 'staging', sensitive: false, note: '', createdAt: null, updatedAt: null },
    ]

    expect(() => serviceConfigFormToEnvironmentPayload(form)).toThrow('环境变量名称不能重复')
  })
})
