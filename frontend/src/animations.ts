// Mock registry of agent-made animations. In v2 these come from the paper
// object (`idea_animation` HTML; `main_idea` is its narration).

export interface IdeaAnimation {
  src: string;
}

export const ANIMATIONS: Record<string, IdeaAnimation> = {
  '2611.34051': {
    src: '/animations/2611.34051.html',
  },
  '2611.29897': {
    src: '/animations/2611.29897.html',
  },
};
