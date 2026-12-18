type Props = { state?: "idle" | "speaking" | "listening" | "thinking" };

export function InterviewerAvatar({ state = "idle" }: Props) {
  return <div className={`interviewer-avatar avatar-${state}`} aria-label={`AI interviewer ${state}`}>
    <div className="avatar-rings" />
    <div className="avatar-head"><div className="avatar-hair" /><div className="avatar-eye eye-left" /><div className="avatar-eye eye-right" /><div className="avatar-mouth" /></div>
    <div className="avatar-shoulders" />
  </div>;
}
