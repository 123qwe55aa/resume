

    const applyLocale = (locale) => {
      const nextLocale = locale === 'en' ? 'en' : 'zh';
      const dict = translations[nextLocale];
      document.documentElement.lang = nextLocale === 'zh' ? 'zh-CN' : 'en';
      document.title = dict["meta.title"];
      document.querySelectorAll('[data-i18n]').forEach((node) => {
        const value = dict[node.dataset.i18n];
        if (!value) return;
        if (node.dataset.i18nHtml === 'true') node.innerHTML = value;
        else node.textContent = value;
      });
      document.querySelectorAll('[data-locale]').forEach((button) => {
        button.setAttribute('aria-pressed', String(button.dataset.locale === nextLocale));
      });
      localStorage.setItem('resume-locale', nextLocale);
    };

    const savedLocale = localStorage.getItem('resume-locale');
    applyLocale(savedLocale || 'zh');
    document.querySelectorAll('[data-locale]').forEach((button) => {
      button.addEventListener('click', () => applyLocale(button.dataset.locale));
    });

    const video = document.getElementById('hero-video');
    let isLoaded = false;
    let videoReady = false;
    let minTimePassed = false;
    const dismissCurtain = () => {
      if (!videoReady || !minTimePassed) return;
      if (isLoaded) return;
      isLoaded = true;
      document.body.dataset.loaded = 'true';
    };
    if (video) {
      video.addEventListener('canplaythrough', () => {
        videoReady = true;
        dismissCurtain();
      });
      video.load();
    }
    // Keep curtain visible at least 2s so it's readable
    setTimeout(() => {
      minTimePassed = true;
      dismissCurtain();
    }, 2000);
    // Hard fallback in case video never loads
    setTimeout(() => {
      videoReady = true;
      dismissCurtain();
    }, 8000);

    let ticking = false;
    const syncVideoToScroll = () => {
      ticking = false;
      if (!isLoaded || !video || !video.duration || video.seeking) return;
      const maxScroll = Math.max(1, document.documentElement.scrollHeight - window.innerHeight);
      const scrollFraction = Math.max(0, Math.min(1, window.scrollY / maxScroll));
      video.currentTime = scrollFraction * video.duration;
    };
    const requestVideoSync = () => {
      if (ticking) return;
      ticking = true;
      requestAnimationFrame(syncVideoToScroll);
    };
    window.addEventListener('scroll', requestVideoSync, { passive: true });
    window.addEventListener('resize', requestVideoSync);
    video?.addEventListener('loadedmetadata', requestVideoSync);
    video?.addEventListener('canplay', requestVideoSync);

    const revealObserver = new IntersectionObserver((entries) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          entry.target.dataset.reveal = 'visible';
          revealObserver.unobserve(entry.target);
        }
      });
    }, { rootMargin: '-50px' });
    document.querySelectorAll('[data-reveal]').forEach((el) => revealObserver.observe(el));

    // Loop typing effect for footer title
    const typingTitle = document.getElementById('typing-title');
    if (typingTitle) {
      const texts = {zh: translations.zh['footer.title'], en: translations.en['footer.title']};
      let currentLang = document.documentElement.lang === 'en' ? 'en' : 'zh';
      let typingActive = false;
      let typingTimers = [];

      const clearTimers = () => {
        typingTimers.forEach(t => clearTimeout(t));
        typingTimers = [];
      };

      const startLoop = () => {
        clearTimers();
        const fullText = texts[currentLang] || texts.zh;
        typingTitle.textContent = '';
        typingTitle.classList.add('typing-cursor');

        const typeForward = () => {
          let i = 0;
          const step = () => {
            if (i < fullText.length) {
              typingTitle.textContent = fullText.slice(0, i + 1);
              i++;
              typingTimers.push(setTimeout(step, 80));
            } else {
              typingTimers.push(setTimeout(erase, 2000));
            }
          };
          step();
        };

        const erase = () => {
          let i = fullText.length;
          const step = () => {
            if (i > 0) {
              i--;
              typingTitle.textContent = fullText.slice(0, i);
              typingTimers.push(setTimeout(step, 50));
            } else {
              typingTimers.push(setTimeout(typeForward, 300));
            }
          };
          step();
        };

        typeForward();
      };

      const stopLoop = () => {
        clearTimers();
        typingTitle.classList.remove('typing-cursor');
        typingTitle.textContent = texts[currentLang] || texts.zh;
      };

      const typingObserver = new IntersectionObserver((entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            if (!typingActive) {
              typingActive = true;
              startLoop();
            }
          } else {
            if (typingActive) {
              typingActive = false;
              stopLoop();
            }
          }
        });
      }, { threshold: 0.2 });
      typingObserver.observe(typingTitle);

      // Update text on locale change
      document.querySelectorAll('[data-locale]').forEach((button) => {
        button.addEventListener('click', () => {
          currentLang = button.dataset.locale === 'en' ? 'en' : 'zh';
          if (typingActive) {
            startLoop();
          } else {
            typingTitle.textContent = texts[currentLang] || texts.zh;
          }
        });
      });
    }
