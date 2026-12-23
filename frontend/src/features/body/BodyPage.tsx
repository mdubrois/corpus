import { twoColumns } from '../../shared/ui/styles';
import TimelinePanel from '../timeline/TimelinePanel';
import BodyPanel from './BodyPanel';

export default function BodyPage() {
  return (
    <div className={twoColumns}>
      <BodyPanel />
      <TimelinePanel compact />
    </div>
  );
}
