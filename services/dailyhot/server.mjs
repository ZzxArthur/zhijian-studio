import { serve } from '@hono/node-server'
import app from 'dailyhot-api/dist/app.js'

serve({ fetch: app.fetch, hostname: '127.0.0.1', port: 6688 })
