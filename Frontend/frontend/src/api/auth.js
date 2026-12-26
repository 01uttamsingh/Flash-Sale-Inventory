import client from './client'
import axios from 'axios'

const BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api/v1'

export const register = (data) => client.post('/auth/register/', data)

export const login = (data) => axios.post(`${BASE_URL}/auth/token/`, data)

export const refreshToken = (refresh) =>
  axios.post(`${BASE_URL}/auth/token/refresh/`, { refresh })

export const getMe = () => client.get('/auth/me/')
