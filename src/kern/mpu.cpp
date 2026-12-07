INTERFACE [mpu]:

#include <cxx/avl_tree>

#include "l4_fpage.h"
#include "l4_msg_item.h"
#include "mem_layout.h"
#include "warn.h"

class Mpu_regions;
class Mpu_regions_mask;

/**
 * Generic, implementation agnostic MPU region attributes.
 */
class Mpu_region_attr
{
  L4_fpage::Rights _rights;
  L4_snd_item::Memory_type _type;
  bool _enabled;

  constexpr Mpu_region_attr(L4_fpage::Rights rights,
                            L4_snd_item::Memory_type type,
                            bool enabled)
  : _rights(rights), _type(type), _enabled(enabled)
  {}

public:
  Mpu_region_attr() = default;

  friend constexpr bool operator == (Mpu_region_attr const &lhs,
                                     Mpu_region_attr const &rhs) = default;

  static constexpr Mpu_region_attr
  make_attr(L4_fpage::Rights rights,
            L4_snd_item::Memory_type type = L4_snd_item::Memory_type::Normal(),
            bool enabled = true)
  {
    return Mpu_region_attr(rights, type, enabled);
  }

  constexpr L4_fpage::Rights rights() const { return _rights; }
  constexpr L4_snd_item::Memory_type type() const { return _type; }
  constexpr bool enabled() const { return _enabled; }

  inline void add_rights(L4_fpage::Rights rights)
  {
    _rights |= rights;
  }

  inline void del_rights(L4_fpage::Rights rights)
  {
    _rights &= ~rights;
  }
};

/**
 * Residency class of a logical MPU region.
 *
 * With MPUltiplex, the replacement policy evicts regions of lower classes
 * first and never evicts `Pinned` regions. Without MPUltiplex, all regions are
 * `Normal`.
 *
 * The values are visible to user space. `Pinned` is the largest value, so
 * that further classes can be added below it.
 */
enum class Mpu_residency : signed char
{
  Low = -1,     ///< Evict before `Normal` regions.
  Normal = 0,
  High = 1,     ///< Evict only if no region of a lower class is evictable.
  Pinned = 127, ///< Never evict, see `Mpu_regions::may_pin()`.
};

struct Mpu_region_base
{
  constexpr Mpu_region_base();
  Mpu_region_base(Mword start, Mword end, Mpu_region_attr a);

  constexpr Mword start() const;
  constexpr Mword end() const;
  constexpr Mpu_region_attr attr() const;

  inline void start(Mword start);
  inline void end(Mword end);
  inline void attr(Mpu_region_attr attr);
  inline void disable();

  friend bool operator < (Mpu_region_base const &lhs, Mpu_region_base const &rhs)
  { return lhs.end() < rhs.start(); }

  constexpr bool contains(Mword addr) const
  { return start() <= addr && addr <= end(); }
};

//---------------------------------------------------------------------------
INTERFACE [mpu && !mpultiplex]:

/**
 * A single MPU region.
 *
 * Regions are organized as nodes in an AVL tree, keyed by start address. The
 * architecture extends its base struct with the actual data for the hardware.
 * All addresses are inclusive!
 */
struct Mpu_region
: public Mpu_region_base,
  public cxx::Avl_tree_node
{
  using Mpu_region_base::Mpu_region_base;

  using Key_type = Mword;
  static Key_type key_of(Mpu_region const *r)
  { return r->start(); }

  Mpu_region_base const &current() const { return *this; }

  /// Nothing to merge without multiplexing.
  void compact() {}

  /// Residency classes only matter for multiplexing.
  Mpu_residency residency() const { return Mpu_residency::Normal; }
  void residency(Mpu_residency) {}
};

//---------------------------------------------------------------------------
INTERFACE [mpu && mpultiplex]:

#include <cxx/dlist>

#include "panic.h"
#include "ref_obj.h"

/**
 * One version of the contents of an MPU region.
 *
 * Snapshots reference versions via `Ref_ptr`. A version that is referenced by
 * at least one snapshot is never modified.
 *
 * Every version holds one reference on itself on behalf of its owning
 * `Mpu_region` from its creation on. Hence, the reference count never drops
 * to zero through a `Ref_ptr`, and a count of one means that no snapshot
 * references the version. Deltas are freed explicitly by their region.
 */
struct Mpu_region_version
: public Mpu_region_base,
  public Ref_cnt_obj
{
  Mpu_region_version()
  { owner_ref(); }

  Mpu_region_version(Mword start, Mword end, Mpu_region_attr a)
  : Mpu_region_base(start, end, a)
  { owner_ref(); }

  explicit Mpu_region_version(Mpu_region_base const &b)
  : Mpu_region_base(b)
  { owner_ref(); }

  Mpu_region_version(Mpu_region_version const &) = delete;

  // Whether any snapshot references this version.
  bool referenced() const { return ref_cnt() > 1; }

  // Never called: the owner reference keeps the count above zero.
  void operator delete(void *)
  { panic("Mpu_region_version: unexpected delete via Ref_ptr\n"); }

private:
  void owner_ref() { inc_ref(); }
};

using Mpu_region_version_ptr = Ref_ptr<Mpu_region_version>;

/**
 * A newer version of an MPU region.
 *
 * Deltas form a list per region, ordered from oldest to newest. The base
 * version lives in the `Mpu_region` object itself and is always the oldest
 * one.
 */
struct Mpu_region_delta
: public Mpu_region_version,
  public cxx::D_list_item
{
  explicit Mpu_region_delta(Mpu_region_base const &b) : Mpu_region_version(b) {}
};

/**
 * A single (logical) MPU region.
 *
 * Regions are organized as nodes in an AVL tree, keyed by start address. The
 * region itself stores the *oldest* version of its contents. Modifications
 * of a version that is referenced by a snapshot are appended as new deltas
 * (copy-on-write). All accessors operate on the newest version. All
 * addresses are inclusive!
 */
struct Mpu_region
: private Mpu_region_version,
  public cxx::Avl_tree_node
{
  Mpu_region() = default;
  Mpu_region(Mword start, Mword end, Mpu_region_attr a)
  : Mpu_region_version(start, end, a) {}

  /**
   * Regions never move: snapshots reference their base versions in place
   * (see `Mpu_regions::reserve()`).
   */
  Mpu_region(Mpu_region const &) = delete;
  Mpu_region &operator=(Mpu_region const &) = delete;

  using Key_type = Mword;
  static Key_type key_of(Mpu_region const *r)
  { return r->start(); }

  /// Newest version of this region.
  Mpu_region_version const &current() const
  { return has_deltas() ? *newest() : base(); }

  /// Oldest version of this region.
  Mpu_region_version const &base() const
  { return *static_cast<Mpu_region_version const *>(this); }

  Mword start() const { return current().start(); }
  Mword end() const { return current().end(); }
  Mpu_region_attr attr() const { return current().attr(); }
  bool contains(Mword addr) const { return current().contains(addr); }

  /// Newest version of this region, for taking a reference.
  Mpu_region_version *current_ptr()
  {
    if (_deltas.empty())
      return base_ptr();
    return newest();
  }

  /// Oldest version of this region, for taking a reference.
  Mpu_region_version *base_ptr()
  { return static_cast<Mpu_region_version *>(this); }

  bool has_deltas() const { return !_deltas.empty(); }

  /// Merge and free versions that are no longer referenced by any snapshot.
  void compact();

  /**
   * Residency class. It is not part of the region contents and thus not
   * versioned: snapshots read it when capturing or refreshing.
   */
  Mpu_residency residency() const { return _residency; }

private:
  /// Modifications are reserved to `Mpu_regions`, see `Mpu_regions::modify`.
  friend class Mpu_regions;

  void start(Mword start) { writable().start(start); }
  void end(Mword end) { writable().end(end); }
  void attr(Mpu_region_attr attr) { writable().attr(attr); }
  void disable() { writable().disable(); }
  void residency(Mpu_residency r) { _residency = r; }

  Mpu_region_version &writable();

  /// \pre `has_deltas()`
  Mpu_region_delta *newest() const { return *--_deltas.end(); }

  /*
   * `_residency` and `_index` are declared before `_deltas` so that they fill
   * the tail padding of the AVL tree node.
   */
  Mpu_residency _residency = Mpu_residency::Normal;
  /// Logical index in the owning `Mpu_regions`, see `Mpu_regions::index()`.
  unsigned short _index = 0;
  cxx::D_list<Mpu_region_delta> _deltas;
};

static_assert(sizeof(Mpu_region) == sizeof(Mpu_region_version)
                                    + sizeof(cxx::Avl_tree_node)
                                    + sizeof(cxx::D_list<Mpu_region_delta>),
              "Mpu_region: _residency/_index should not increase its size");

/// See mpu-mpultiplex.cpp.
class Snapshot;

using Mpu_region_block = Mpu_region[Config::Mpultiplex_block_size];

//---------------------------------------------------------------------------
INTERFACE [mpu]:

/**
 * Interface to the CPUs MPU.
 */
class Mpu
{
public:
  /**
   * Initialize MPU.
   *
   * Brings the MPU into a defined state. Called by platform code before any
   * regions are setup.
   */
  static void init();

  /**
   * Write back changes to hardware.
   *
   * \param regions  The Mpu_regions object that was updated.
   * \param touched  Impacted regions.
   * \param inplace  Update region directly instead of performing a safe
   *                 disable-update-enable sequence.
   */
  static void sync(Mpu_regions const &regions, Mpu_regions_mask const &touched,
                   bool inplace = false);

  /**
   * Like `sync()`, but writes logical region i into physical slot i, in
   * ascending order. Without MPUltiplex, this is what `sync()` does anyway.
   * With MPUltiplex, it is for code running before multiplexing started or
   * without a thread context, i.e. without access to per-CPU data (early boot
   * of a CPU).
   *
   * Newer region versions (deltas) live on the kernel heap. A CPU that has
   * not loaded the heap region yet must do so with `write_early()` first.
   * Even well-known regions may have deltas, e.g. `Kip_init::map_kip()`
   * changes the kernel text and KIP regions after multiplexing started.
   */
  static void sync_early(Mpu_regions const &regions,
                         Mpu_regions_mask const &touched,
                         bool inplace = false);

  /**
   * Write the single region `r` into physical slot `slot` before
   * multiplexing started on this CPU, see `sync_early()`.
   *
   * \param slot  The slot to update.
   * \param r     The region to write. Must not be a region version on the
   *              kernel heap unless the heap is already accessible.
   */
  static void write_early(unsigned slot, Mpu_region_base const &r);

  /**
   * Update MPU with new regions list.
   *
   * Write back all `regions` into hardware.
   */
  static void update(Mpu_regions const &regions);

  /**
   * Get number of supported regions.
   *
   * \return Number of hardware regions, but at most Mem_layout::Mpu_regions.
   */
  static unsigned regions();

  /**
   * Initialize allocation functionality used by MPU code.
   */
  static void init_alloc();

  /**
   * Check whether a fault at `address` hit a region that is part of the
   * active snapshot but currently not in a physical MPU slot. If so, swap it
   * in (random replacement) and return true. Always false without MPUltiplex.
   */
  static bool check_and_handle_multiplex_fault(Mword address);

  /**
   * Get the physical slots of the ku_mem regions of `regions`, i.e. its
   * disabled user regions.
   *
   * \param regions  Region set whose ku_mem regions are requested.
   * \param logical  Logical slots of the ku_mem regions. Returned unchanged
   *                 if `regions` is not loaded, e.g. without MPUltiplex or
   *                 before it is ready (logical == physical slot).
   */
  static Unsigned32 ku_mem_mask(Mpu_regions const &regions, Unsigned32 logical);

  /**
   * Drop the cached (i.e. not current) snapshot of `regions` on this CPU, if
   * any. See `Mem_space::sync_mpu_state()`.
   */
  static void drop_cached(Mpu_regions const &regions);

private:
  /**
   * Directly write a region into the specified hardware slot.
   *
   * \param slot     The slot to update.
   * \param r        The region to write.
   * \param inplace  Update region directly instead of performing a safe
   *                 disable-update-enable sequence.
   */
  static void direct_write(unsigned slot, Mpu_region_base const &r, bool inplace);
  // Disable physical slot `p`.
  static void hw_disable(unsigned p);
  // Finish a sequence of `direct_write()`/`hw_disable()` calls.
  static void hw_done();
};

//---------------------------------------------------------------------------
INTERFACE [mpu && !mpultiplex]:

#include "bitmap.h"

using Bitmap_type = Bitmap<Mem_layout::Mpu_regions>;

//---------------------------------------------------------------------------
INTERFACE [mpu && mpultiplex]:

#include "dynamic_bitmap.h"

using Bitmap_type =
  Dynamic_bitmap<Config::Mpultiplex_block_size, Mpu::Dynamic_bitmap_allocator>;

//---------------------------------------------------------------------------
INTERFACE [mpu]:

/**
 * Bit mask of MPU regions.
 */
class Mpu_regions_mask : public Bitmap_type
{
public:
  // Required to make it compatible with Mpu_regions_update::Updates
  using Bitmap_type::operator=;
};

/**
 * MPU region update result.
 *
 * Updating MPU regions requires that the changed regions are written back to
 * hardware. Because a single update can affect multiple regions, this class
 * tracks the affected ones.
 *
 * Additionally, an "error" state is possible if an update failed.
 */
class Mpu_regions_update : private Mpu_regions_mask
{
  unsigned char _error_state = 0;

public:
  // only add up to 8 error cases
  enum Error {
    Error_no_err    = 0,
    // errors are sorted by priority, if there are multiple errors, only the
    // highest-priority one is returned by Mpu_regions_update::error()
    Error_no_mem    = 1 << 0, //< Out of regions.
    Error_collision = 1 << 1, //< New region collides with existing, incompatible one.
  };

  Mpu_regions_update(Mpu_regions_update const &) = default;
  Mpu_regions_update &operator=(Mpu_regions_update const &) = default;

  /**
   * Add a region to the update set.
   */
  inline void set_updated(unsigned region)
  { set_bit(region); }

  /**
   * Combine updates.
   *
   * Errors are sticky, that is, if any of the operands is in the error state,
   * the result will also be in an error state. This is just a safety measure.
   * The caller should check each individual update operation for errors.
   */
  Mpu_regions_update &operator|=(Mpu_regions_update const &other) &
  {
    _error_state |= other._error_state;
    this->Bitmap_type::operator|=(other);
    return *this;
  }

  /**
   * Bool operator testing if update succeeded.
   */
  explicit operator bool() const
  { return !static_cast<bool>(_error_state); }

  /**
   * Fetch update result.
   *
   * It is the responsibility of the caller to check for errors before.
   */
  Mpu_regions_mask value() const
  {
    Mpu_regions_mask ret;
    ret = *this;
    return ret;
  }

  /**
   * Returns error code in case update failed.
   */
  Error error() const
  {
    int lsb_set = __builtin_ffs(_error_state) - 1;
    return lsb_set < 0 ? Error_no_err : static_cast<Error>(1 << lsb_set);
  }
};

//---------------------------------------------------------------------------
INTERFACE [mpu && !mpultiplex]:

/*
 * The size parameters exist for compatibility with MPUltiplex. Without it,
 * masks always cover `Mem_layout::Mpu_regions`.
 */
EXTENSION class Mpu_regions_mask
{
public:
  explicit Mpu_regions_mask(unsigned = Mem_layout::Mpu_regions)
  { clear_all(); }
};

EXTENSION class Mpu_regions_update
{
public:
  explicit Mpu_regions_update(unsigned size = Mem_layout::Mpu_regions)
  : Mpu_regions_mask(size)
  {}

  explicit Mpu_regions_update(Error error,
                              unsigned size = Mem_layout::Mpu_regions)
  : Mpu_regions_mask(size)
  { _error_state |= error; }
};

//---------------------------------------------------------------------------
INTERFACE [mpu]:

/**
 * List of MPU regions.
 *
 * The size is determined by Mem_layout::Mpu_regions. Any updates of the list
 * need to be written back explicitly to hardware, either by Mpu::sync() or
 * Mpu::update().
 *
 * Usually, regions need to be aligned to the granularity of the MPU hardware.
 * This class does *not* perform checks to verify this invariant. This is the
 * responsibility of the caller.
 */
class Mpu_regions
{
  using Region_tree = cxx::Avl_tree<Mpu_region, Mpu_region>;
  friend class Snapshot;

public:
  /// Newest version of region `i`.
  Mpu_region_base const &operator[](unsigned i) const &
  { return region(i).current(); }
  Mpu_region_base const &operator[](unsigned i) const && = delete;

  Mpu_regions_mask const& used()     const { return _used_mask; }
  Mpu_regions_mask const& reserved() const { return _reserved; }
  unsigned                size()     const { return _size; }

private:
  Mpu_region &operator[](unsigned i) &
  { return region(i); }
  Mpu_region &operator[](unsigned i) && = delete;

  Mpu_region *next(Mpu_region const *r) const
  {
    // Cannot overflow: there are no single-byte regions and start() is always
    //                  aligned to the MPU granularity.
    return _used_tree.lower_bound_node(r->start() + 1U);
  }

  Mpu_region *prev(Mpu_region const *r) const
  {
    if (r->start() == 0)
      return nullptr;
    // Can underflow: the guard in the previous line catches this.
    return _used_tree.last_less_equal_node(r->start() - 1U);
  }

  /**
   * Grow the region set by allocating additional region blocks.
   *
   * Only available with MPUltiplex, see mpu-mpultiplex.cpp. It is declared
   * here because call sites guard it with
   * `if constexpr (TAG_ENABLED(mpultiplex))`, and discarded statements outside
   * of templates still need declared names. Without MPUltiplex it is left
   * undefined, so an unguarded call fails to link.
   *
   * \return The new size of the region set.
   */
  size_t grow();

  /**
   * Whether another pinned region fits into the hardware MPU.
   *
   * Only available with MPUltiplex, see mpu-mpultiplex.cpp. Declared here for
   * the same reason as `grow()`.
   */
  bool may_pin() const;

  /**
   * Remove a used region.
   *
   * \param into  Region that absorbs `r` (merge), if any. It takes over the
   *              higher residency class of both.
   *
   * \return The successor of the removed region, or nullptr if there is none.
   */
  Mpu_region *erase(Mpu_region *r, Mpu_region *into = nullptr)
  {
    if (into && into->residency() < r->residency())
      into->residency(r->residency());

    bump_generation();
    _used_mask.clear_bit(index(r));
    // A region allocated later starts out as `Normal`.
    r->residency(Mpu_residency::Normal);
    r->compact();
    r->disable();
    _used_tree.erase(r->start());
    // `r` is no longer in the tree, so this yields its former successor.
    return _used_tree.lower_bound_node(r->start());
  }

  /**
   * Inserts a new region.
   *
   * \return Whether the region was successfully inserted,
   *         i.e. its key was not already present.
   */
  bool insert(Mpu_region *r)
  {
    bump_generation();
    _used_mask.set_bit(index(r));
    auto [node, was_not_in_tree_before] = _used_tree.insert(r);
    return was_not_in_tree_before;
  }

  /**
   * Route all modifications to `Mpu_region`s through these `modify`-functions,
   * so that we can give the following correctness guarantees:
   *   - updates to the key value (start) lead to reinsertion into the AVL tree
   *   - region versions no longer referenced by any snapshot are merged
   *     before the region is changed
   */
  enum Modification { Start, End, Full };
  template<Modification M>
  void modify(Mpu_region *r, Mword value)
  {
    static_assert(M == Start || M == End,
                  "Use modify<Full>(r, start, end, attr) for full assignment");
    bump_generation();
    r->compact();
    if constexpr (M == Start)
      {
        // future optimization opportunity:
        // All current callers modify the start without crossing a neighboring
        // region (in-order position of `r` in the tree stays valid). We could
        // update the key in place and save the reinsertion (and maybe assert
        // the neighbor ordering invariant). The tree consistency would then
        // depend on a caller invariant tho.
        _used_tree.erase(r->start());
        r->start(value);
        [[maybe_unused]] auto [node, was_not_in_tree_before]
          = _used_tree.insert(r);
        assert(was_not_in_tree_before);
      }
    else
      {
        r->end(value);
      }
  }

  template<Modification M>
  void modify(Mpu_region *r, Mword start, Mword end, Mpu_region_attr attr)
  {
    static_assert(M == Full, "This overload is only for full assignment");
    bump_generation();
    r->compact();
    r->start(start);
    r->end(end);
    r->attr(attr);
  }

  unsigned _size;
  Mpu_regions_mask _reserved;
  Mpu_regions_mask _used_mask;  ///< Bit mask of occupied regions
  Region_tree _used_tree;       ///< Sorted tree (by address) of used regions
};

//---------------------------------------------------------------------------
INTERFACE [mpu && !mpultiplex]:

EXTENSION class Mpu_regions
{
public:
  /**
   * Construct new MPU region list.
   *
   * \param reserved  Map of regions that are not allocatable.
   */
  explicit Mpu_regions(Mpu_regions_mask const &reserved)
  : _size(Mpu::regions()), _reserved(reserved)
  {}

  enum class Init { Reserved_regions };

  /**
   * Construct new MPU region list.
   *
   * This is *not* a copy constructor! The other Mpu_regions object that is
   * passed will be used as a reserved-regions template. To enable fast
   * context switches, the used regions of the other object are still copied.
   */
  explicit Mpu_regions(Mpu_regions const &other, Init)
  : _size(other._size), _reserved(other._reserved)
  {
    _reserved |= other._used_mask;
    for (Mpu_region const &i : other._used_tree)
      {
        unsigned idx = other.index(&i);
        Mpu_region &r = (*this)[idx];
        r.start(i.start());
        r.end(i.end());
        r.attr(i.attr());
      }
  }

  // Hardware view used by Mpu::update(): logical == physical slot.
  Mpu_region_base const &hw_slot(unsigned i) const { return (*this)[i]; }
  unsigned hw_count() const { return size(); }
  Mword hw_keep_mask() const { return *_reserved.raw(); }

private:
  Mpu_region const &region(unsigned i) const { return _regions[i]; }
  Mpu_region &region(unsigned i) { return _regions[i]; }

  unsigned index(Mpu_region const *r) const { return r - _regions; }

  // Without multiplexing there are no snapshots to keep up to date.
  void bump_generation() {}

  Mpu_region _regions[Mem_layout::Mpu_regions];
};

EXTENSION class Mpu
{
public:
  static Mpu_regions const &prepare_update(Mpu_regions const &regions)
  { return regions; }
};

//---------------------------------------------------------------------------
IMPLEMENTATION [mpu]:

#include "panic.h"

// Defaults without MPUltiplex, overridden in mpu-mpultiplex.cpp.
IMPLEMENT_DEFAULT static inline void Mpu::init_alloc() {}
IMPLEMENT_DEFAULT static inline void Mpu::drop_cached(Mpu_regions const &) {}

IMPLEMENT_DEFAULT static inline
Unsigned32
Mpu::ku_mem_mask(Mpu_regions const &, Unsigned32 logical)
{ return logical; }

IMPLEMENT_DEFAULT static inline
bool
Mpu::check_and_handle_multiplex_fault(Mword)
{ return false; }

IMPLEMENT_DEFAULT static
void
Mpu::sync(Mpu_regions const &regions, Mpu_regions_mask const &touched,
          bool inplace)
{ sync_early(regions, touched, inplace); }

IMPLEMENT static
void
Mpu::sync_early(Mpu_regions const &regions, Mpu_regions_mask const &touched,
                bool inplace)
{
  // Without MPUltiplex, region sets never exceed the hardware regions.
  if constexpr (TAG_ENABLED(mpultiplex))
    if (unsigned i = touched.ffs(Mpu::regions()))
      panic("MPU: region %u exceeds hardware before MPUltiplex init\n",
            i - 1);

  unsigned i = 0;
  while (i < touched.size() && (i = touched.ffs(i)))
    direct_write(i - 1, regions[i - 1], inplace);

  hw_done();
}

IMPLEMENT static
void
Mpu::write_early(unsigned slot, Mpu_region_base const &r)
{
  direct_write(slot, r, false);
  hw_done();
}

/**
 * Try to add a new region.
 *
 * If the new region overlaps with one or more existing regions, the page
 * attributes are checked and the existing regions are either extended or the
 * call fails.
 *
 * \param start  Start address of region.
 * \param end    End address of region.
 * \param attr   Region memory attributes.
 * \param join   Allow coalescing of adjacent regions with same attributes.
 * \param slot   Region index that shall be allocated or -1 to search for
 *               free entry.
 *
 * \return The mask of region slots that have been updated and that
 *         need to be synced to HW, or an error.
 */
PUBLIC inline NEEDS[Mpu_regions::extend, Mpu_regions::find_free]
Mpu_regions_update
Mpu_regions::add(Mword start, Mword end, Mpu_region_attr attr, bool join = true,
                 int slot = -1)
{
  // Find existing regions left and right of the new region. In case of a
  // collision the existing regions need to be extended and optimized.
  Mpu_region *right = nullptr;
  Mpu_region *first_overlap = nullptr;
  Mpu_region *left = _used_tree.last_less_equal_node(start);
  if (left && left->end() >= start)
    first_overlap = left;
  else
    {
      // No region can start exactly at `start` without overlapping, hence this
      // is the first region to the right of `start`.
      right = _used_tree.lower_bound_node(start);
      if (right && right->start() <= end)
        first_overlap = right;
    }

  if (first_overlap)
    {
      if (join) [[likely]]
        return extend(first_overlap, attr, start, end); // Slow path
      else
        return Mpu_regions_update(Mpu_regions_update::Error_collision);
    }

  Mpu_regions_update updates(size());
  Mpu_region *r = nullptr;

  /*
   * Possibly join with left region. Can be safely extended if attributes
   * match because possible collisions were tested already above.
   */
  if (left && (left->end() + 1U == start) && left->attr() == attr && join)
    {
      updates.set_updated(index(left));
      modify<End>(left, end);
      r = left;
    }

  /*
   * Possibly join with right region. The new region might have already been
   * joined with the left region. In this case the right region is discarded.
   * Otherwise the right region is extended to the left.
   */
  if (right && (right->start() == end + 1U) && right->attr() == attr && join)
    {
      updates.set_updated(index(right));

      if (r) // r == left
        {
          modify<End>(r, right->end());
          erase(right, r);
        }
      else
        {
          modify<Start>(right, start);
          r = right;
        }
    }

  // done in case we joined one of the existing regions
  if (r)
    return updates;

  // A new disabled region (ku_mem) is pinned in the hardware MPU, see
  // Snapshot::flags_of().
  if constexpr (TAG_ENABLED(mpultiplex))
    if (!attr.enabled() && !may_pin())
      return Mpu_regions_update(Mpu_regions_update::Error_no_mem, size());

  // Could not join an existing region. We need to allocate a new slot.
  r = find_free(slot);
  if (!r)
    {
      if constexpr (!TAG_ENABLED(mpultiplex))
        return Mpu_regions_update(Mpu_regions_update::Error_no_mem, size());
      else
        {
          // Growing cannot free an explicitly requested slot that is in use.
          if (slot >= 0)
            return Mpu_regions_update(Mpu_regions_update::Error_no_mem,
                                      size());

          // Merging an empty update only grows `updates` to the new size.
          // Unlike resize(), `|=` is available with and without MPUltiplex.
          Mpu_regions_update m(grow());
          updates |= m;

          r = find_free();
          assert(r);
        }
    }

  // No reinsertion needed, because 'r' was free, therefore unused.
  modify<Full>(r, start, end, attr);
  insert(r);

  updates.set_updated(index(r));
  return updates;
}

/**
 * Delete region.
 *
 * Deleting the middle part of a region will result in occupying another
 * slot. The region list is grown if no slot is free.
 *
 * \param start      Start of deleted region
 * \param end        End of deleted regions
 * \param attr[out]  Optional output parameter that receives the attributes of
 *                   the deleted region.
 *
 * \return The mask of region slots that have been updated and that
 *         need to be synced to HW.
 */
PUBLIC inline NEEDS[Mpu_regions::find_free]
Mpu_regions_update
Mpu_regions::del(Mword start, Mword end, Mpu_region_attr *attr = nullptr)
{
  Mpu_regions_update updates(size());

  // Find the first region that ends at or after `start`.
  Mpu_region *i = _used_tree.last_less_equal_node(start);
  if (!i || i->end() < start)
    i = _used_tree.lower_bound_node(start);

  while (i && i->start() <= end)
    {
      updates.set_updated(index(i));
      if (attr)
          *attr = i->attr();

      if (i->start() >= start && i->end() <= end)
        {
          // region is fully covered -> delete
          i = erase(i);
        }
      else if (i->start() < start && i->end() > end)
        {
          // Disabled regions (ku_mem) are never split: they are not in the
          // mapping database and are unmapped from their start (see
          // Task::unmap_ku_mem_chunk()). Splitting one would add a pinned
          // region without checking may_pin().
          assert(i->attr().enabled());

          // unmap range falls inside of region -> split
          Mpu_region *r = find_free();
          if constexpr (TAG_ENABLED(mpultiplex))
            {
              if (!r)
                {
                  // Growing does not move regions, `i` stays valid.
                  // Merging an empty update only grows `updates` to the new
                  // size. Unlike resize(), `|=` is available with and without
                  // MPUltiplex.
                  Mpu_regions_update m(grow());
                  updates |= m;

                  r = find_free();
                  assert(r);
                }
            }
          else if (!r)
            {
              // no further regions available -> delete whole region
              WARN("Dropped whole region [" L4_MWORD_FMT ":" L4_MWORD_FMT
                   "] while deleting  [" L4_MWORD_FMT ":" L4_MWORD_FMT "]\n",
                   i->start(), i->end(), start, end);
              erase(i);
              break;
            }

          updates.set_updated(index(r));

          // No reinsertion needed, because 'r' was free, therefore unused.
          modify<Full>(r, end + 1U, i->end(), i->attr());

          // Both parts keep the residency class. A second pinned part must
          // fit into the hardware MPU, otherwise it is only `High`.
          Mpu_residency res = i->residency();
          if constexpr (TAG_ENABLED(mpultiplex))
            if (res == Mpu_residency::Pinned && !may_pin())
              res = Mpu_residency::High;
          r->residency(res);

          modify<End>(i, start - 1U);

          insert(r);
          break;
        }
      else if (i->start() < start)
        {
          // Upper part of region overlaps with unmap range.
          modify<End>(i, start - 1U);
          i = next(i);
        }
      else
        {
          // Lower part of region overlaps with unmap range.
          modify<Start>(i, end + 1U);
          break;
        }
    }

  return updates;
}

/**
 * Find region covering the given address.
 *
 * \param addr  The search address.
 *
 * \return nullptr if no region was found, otherwise the pointer to the region.
 */
PUBLIC inline
Mpu_region const *
Mpu_regions::find(Mword addr) const
{
  if (auto n = _used_tree.last_less_equal_node(addr);
      n && n->contains(addr))
    {
      return n;
    }

  return nullptr;
}

PUBLIC inline
Mpu_region const *
Mpu_regions::find_next(Mword addr) const
{
  return _used_tree.lower_bound_node(addr);
}

/**
 * Dump regions list.
 */
PUBLIC
void
Mpu_regions::dump() const
{
  unsigned i = 0;
  printf("Used MPU regions:\n");
  while (i < _used_mask.size() && (i = _used_mask.ffs(i)))
    {
      auto const& r    = (*this)[i - 1];
      auto const& attr = r.attr();
      printf("  [" L4_MWORD_FMT ".." L4_MWORD_FMT ", %c%c, %cR%c%c]@%u\n",
             r.start(),
             r.end(),
             attr.enabled() ? '+' : '-',
             (attr.type() == L4_snd_item::Memory_type::Normal())
                ? 'N'
                : ((attr.type() == L4_snd_item::Memory_type::Uncached())
                    ? 'U' : 'B'),
             (attr.rights() & L4_fpage::Rights::U()) ? 'U' : '-',
             (attr.rights() & L4_fpage::Rights::W()) ? 'W' : '-',
             (attr.rights() & L4_fpage::Rights::X()) ? 'X' : '-',
             i);
    }
  printf("\n");
}

/**
 * Allocate a free region.
 *
 * If a specific slot is requrested it might be a reserved one.
 *
 * \param slot  Region number that shall be allocated. If negative, an empty
 *              region is searched.
 * \return Pointer to free region, nullptr otherwise.
 */
PRIVATE inline
Mpu_region *
Mpu_regions::find_free(int slot = -1)
{
  if (slot < 0)
    {
      Mpu_regions_mask avail = _reserved;
      avail |= _used_mask;
      avail.invert();
      unsigned i = avail.ffs(0);
      if (i == 0 || i > size())
        return nullptr;

      return &(*this)[i - 1];
    }
  else
    {
      if (_used_mask[slot])
        return nullptr;
      return &(*this)[slot];
    }
}

/**
 * Slow path to extend an existing region(s).
 *
 * \param first   The leftmost region that overlaps (partially) with the new
 *                region.
 * \param attr    The attributes of the new region.
 * \param start   Start address (inclusive) of the new region
 * \param end     End address (inclusive) of the new region
 */
PRIVATE inline
Mpu_regions_update
Mpu_regions::extend(Mpu_region *first, Mpu_region_attr attr, Mword start,
                    Mword end)
{
  // Make sure all regions that overlap have compatible attributes. Only then
  // we are allowed to coalesce them.
  for (auto i = first; i != nullptr; i = next(i))
    {
      if (end < i->start())
        break;
      else if (i->attr() != attr)
        return Mpu_regions_update(Mpu_regions_update::Error_collision, size());
    }

  // The remainder of the function always works on the first overlapping
  // region. We know that all overlapping regions can be coalesced. So once the
  // current region covers [start,end] we're done.
  Mpu_regions_update updates(size());
  updates.set_updated(index(first));

  // Extend to the left? Will possibly merge with compatible adjacent region.
  // Note that we have to check the attributes again because the check at the
  // entry of the function only verifies overlapping regions, not the adjacent
  // ones.
  //
  // This needs to be done only once because we already start at the first
  // overlapping region.
  if (first->start() > start)
    {
      Mpu_region *left = prev(first);
      if (left && left->end() + 1U >= start && left->attr() == attr)
        {
          Mword new_start = left->start();
          // Remove `left` before reassigning the start of `first` so there is
          // no collision when reinserting into the AVL tree.
          erase(left, first);
          modify<Start>(first, new_start);
          updates.set_updated(index(left));
        }
      else
        modify<Start>(first, start);
    }

  // Extend to the right? Possibly merge with adjacent region. Again, check the
  // attributes before merging because the rightmost, adjacent region might not
  // be compatible. Do it in a loop because multiple regions to the right might
  // be covered.
  while (first->end() < end)
    {
      Mpu_region *right = next(first);
      if (right && right->start() <= end + 1U && right->attr() == attr)
        {
          modify<End>(first, right->end());
          updates.set_updated(index(right));
          erase(right, first);
        }
      else
        modify<End>(first, end);
    }

  return updates;
}
