import client from './client'

export const checkout = (data, idempotencyKey) =>
  client.post('/orders/checkout/', data, {
    headers: { 'Idempotency-Key': idempotencyKey },
  })

export const getOrders = () => client.get('/orders/')

export const cancelOrder = (orderId) => client.post(`/orders/${orderId}/cancel/`)

