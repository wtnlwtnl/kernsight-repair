// A minimal common no_core harness. No compiler-version-specific intrinsics.
// Only the size hierarchy, marker traits, and the vector layout used by the
// pinned tests are needed. This is not a general replacement for core.
#![no_core]
#![feature(no_core, lang_items, auto_traits, repr_simd)]
#![allow(internal_features, non_camel_case_types)]

#[lang = "pointee_sized"]
pub trait PointeeSized {}
#[lang = "meta_sized"]
pub trait MetaSized: PointeeSized {}
#[lang = "sized"]
pub trait Sized: MetaSized {}
#[lang = "destruct"]
pub trait Destruct: PointeeSized {}
#[lang = "copy"]
pub trait Copy: Sized {}
impl Copy for u32 {}
#[lang = "sync"]
pub unsafe auto trait Sync {}
#[lang = "freeze"]
pub unsafe auto trait Freeze {}
pub mod simd {
    #[repr(simd)]
    pub struct i32x4(pub [i32; 4]);
}
#[lang = "drop_glue"]
fn drop_glue<T>(_: &mut T) {}
#[lang = "phantom_data"]
pub struct Marker<T: PointeeSized>;
#[repr(transparent)]
#[lang = "va_list"]
pub struct VaList<'a>(*mut u8, Marker<&'a ()>);
