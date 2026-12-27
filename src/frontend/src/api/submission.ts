import { ApiError } from './contract'

// Client-local receipt evidence, never fields of the v1 request or RunStatus.
export class RejectedSubmissionError extends ApiError {
  constructor(code: string, message: string, public httpStatus?: number) {
    super(code, message); this.name = 'RejectedSubmissionError'
  }
}
export class UnknownSubmissionError extends Error {
  constructor(public httpStatus?: number, public phase: 'response' | 'body' | 'contract' = 'response') {
    super('提交受理结果未确认。'); this.name = 'UnknownSubmissionError'
  }
}
