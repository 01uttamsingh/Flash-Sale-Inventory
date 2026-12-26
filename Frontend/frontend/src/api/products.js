import client from './client'

export const getProducts = () => client.get('/products/')

export const getProduct = (id) => client.get(`/products/${id}/`)

export const createProduct = (data) => client.post('/products/', data)

export const createFlashSale = (data) => client.post('/flash-sales/', data)

export const restockProduct = (id, qty = 10) =>
  client.patch(`/products/${id}/`, { stock_quantity_delta: qty })

export const getBenchmarks = () => client.get('/benchmarks/')

