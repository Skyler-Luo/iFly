import api from '@/services/api'
import CheckinView from '@/views/CheckinView.vue'
import PaymentView from '@/views/PaymentView.vue'
import RescheduleView from '@/views/RescheduleView.vue'
import FlightCard from '@/components/flights/FlightCard.vue'

jest.mock('@/services/api', () => ({
  orders: { pay: jest.fn() },
  tickets: {
    getBoardingPass: jest.fn(),
    getReschedulePreview: jest.fn(),
    reschedule: jest.fn()
  }
}))
jest.mock('element-plus', () => ({ ElMessage: { success: jest.fn(), error: jest.fn() } }))
jest.mock('@/components/CheckinSeatMap.vue', () => ({}))

function view(component) {
  return {
    ...component.data(),
    ...component.methods,
    $message: { success: jest.fn(), error: jest.fn() }
  }
}

beforeEach(() => jest.clearAllMocks())

test('航班卡片按所选舱位显示服务端精确到分的价格', () => {
  const flight = { cabinFares: { business: '1234.56', economy: 0 } }
  expect(FlightCard.methods.cabinPrice.call({ flight }, 'business')).toBe('1234.56')
  expect(FlightCard.methods.cabinPrice.call({ flight }, 'economy')).toBe('0.00')
})

test('确认支付只发一次请求并传递所选支付方式', async () => {
  const vm = view(PaymentView)
  vm.order = { id: 11, status: 'pending', mode: 'demo' }
  for (const key of ['demo', 'expired', 'canPay', 'paymentSuccess']) {
    Object.defineProperty(vm, key, { get: PaymentView.computed[key] })
  }
  vm.paymentMethod = 'wechat'
  vm.isLoading = false
  api.orders.pay.mockResolvedValue({ status: 'paid' })
  await Promise.all([vm.confirmDemo(), vm.confirmDemo()])
  expect(api.orders.pay).toHaveBeenCalledTimes(1)
  expect(api.orders.pay).toHaveBeenCalledWith(11, { payment_method: 'wechat' })
  expect(vm.paymentSuccess).toBe(true)
})

test('改签预览结束前禁止提交，确认时使用预览中的航班', async () => {
  const vm = view(RescheduleView)
  vm.ticketId = 7
  vm.selectedFlight = { id: 8 }
  api.tickets.getReschedulePreview.mockResolvedValue({
    payment_mode: 'demo', fee_info: { total_to_pay: '0.00', refund_amount: '135.00' }
  })
  const request = vm.goToPreview()
  await vm.executeReschedule()
  expect(api.tickets.reschedule).not.toHaveBeenCalled()
  await request
  expect(vm.feePreview.refundAmount).toBe(135)
  api.tickets.reschedule.mockResolvedValue({ new_ticket: { id: 12 } })
  await vm.executeReschedule()
  for (const fn of [api.tickets.getReschedulePreview, api.tickets.reschedule]) {
    expect(fn).toHaveBeenCalledWith(7, { target_flight_id: 8 })
  }
  expect(vm.newTicket.seatNumber).toBe('值机时选座')
  expect(vm.currentStep).toBe(2)
})

test('从搜索页重新打开已值机的登机牌会退出加载状态并显示机票', async () => {
  const vm = view(CheckinView)
  vm.$route = { params: { ticketId: 42 }, query: { boarding: '1' } }
  api.tickets.getBoardingPass.mockResolvedValue({
    boarding_pass: { boarding_pass_number: 'BP123', seat_number: '11A' }
  })
  await vm.initCheckin()
  expect(vm.isLoading).toBe(false)
  expect(vm.showBoardingPass).toBe(true)
  expect(vm.ticket.ticket_id).toBe(42)
  expect(vm.ticket.checked_in).toBe(true)
  expect(vm.selectedSeat).toBe('11A')
})
