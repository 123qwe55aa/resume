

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
      document.querySelectorAll('[data-blog-nav]').forEach((node) => {
        node.textContent = nextLocale === 'en' ? 'Blog' : '博客';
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

    // Resume format chooser modal (PDF / PPTX)
    const downloadDialog = document.getElementById('resume-download-dialog');
    if (downloadDialog && typeof downloadDialog.showModal === 'function') {
      const titleEl = document.getElementById('resume-modal-title');
      const descEl = document.getElementById('resume-modal-desc');
      const pdfLink = document.getElementById('resume-modal-pdf');
      const pptxLink = document.getElementById('resume-modal-pptx');
      const pdfHint = document.getElementById('resume-modal-pdf-hint');
      const pptxHint = document.getElementById('resume-modal-pptx-hint');

      const openFormatModal = (btn) => {
        const uiEn = document.documentElement.lang === 'en';
        const targetLang = btn.dataset.download === 'en' ? 'en' : 'zh';
        const href = btn.getAttribute('href') || '';
        const altHref = btn.dataset.downloadAlt || href;
        const isPrimaryPdf = href.toLowerCase().includes('.pdf');
        pdfLink.href = isPrimaryPdf ? href : altHref;
        pptxLink.href = isPrimaryPdf ? altHref : href;

        if (uiEn) {
          titleEl.textContent = targetLang === 'en' ? 'Download English Resume' : 'Download Chinese Resume';
          descEl.textContent = 'Choose your preferred file format:';
          pdfHint.textContent = 'Fixed layout · best for viewing & sharing';
          pptxHint.textContent = 'Editable PowerPoint source';
        } else {
          titleEl.textContent = targetLang === 'en' ? '下载英文简历' : '下载中文简历';
          descEl.textContent = '请选择需要的简历文件格式：';
          pdfHint.textContent = '排版固定 · 推荐直接阅读与投递';
          pptxHint.textContent = 'PowerPoint 原稿 · 方便二次编辑';
        }
        downloadDialog.showModal();
      };

      document.querySelectorAll('.resume-button[data-download]').forEach((btn) => {
        btn.addEventListener('click', (e) => {
          e.preventDefault();
          openFormatModal(btn);
        });
      });

      [pdfLink, pptxLink].forEach((link) => {
        link.addEventListener('click', () => {
          setTimeout(() => downloadDialog.close('downloaded'), 120);
        });
      });

      downloadDialog.addEventListener('close', () => {
        downloadDialog.returnValue = '';
      });

      // Fallback light-dismiss for browsers without native closedby="any" (e.g. Safari)
      if (!('closedBy' in HTMLDialogElement.prototype)) {
        const isOutside = (e) => {
          const r = downloadDialog.getBoundingClientRect();
          return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
        };
        let pressedOutside = false;
        downloadDialog.addEventListener('pointerdown', (e) => {
          pressedOutside = isOutside(e);
        });
        downloadDialog.addEventListener('pointerup', (e) => {
          if (pressedOutside && isOutside(e)) downloadDialog.close('backdrop');
        });
      }
    }
